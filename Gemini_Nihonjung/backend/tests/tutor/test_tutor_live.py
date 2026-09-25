"""Live ElevenLabs round-trip for the tutor voice pipeline — opt-in, billed, networked.

We cannot drive STT from a microphone in CI, so we **leverage ElevenLabs itself**: TTS synthesizes
a learner utterance to PCM, we stream that PCM into the realtime STT, and assert the transcript.
The full loop then runs the agent (real Gemini) and synthesizes the tutor's reply — a voice-in →
voice-out check with no frontend.

Run it explicitly:

    RUN_TUTOR_LIVE=1 uv run pytest tests/tutor/test_tutor_live.py -v -s

Gated so it never runs in the normal CI gate (`pytest -m "not eval"`).
"""
import asyncio
import base64
import os
import re

import pytest

from app.core.config import get_settings

_S = get_settings()
_JA = re.compile(r"[぀-ヿ㐀-鿿々ー]")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_TUTOR_LIVE") != "1", reason="set RUN_TUTOR_LIVE=1 to run live ElevenLabs tutor tests"),
    pytest.mark.skipif(not _S.elevenlabs_api_key, reason="ELEVENLABS_API_KEY required"),
]


def _synth_pcm(text: str) -> bytes:
    """ElevenLabs TTS -> raw PCM16 16kHz mono (the format the realtime STT consumes)."""
    from elevenlabs.client import ElevenLabs

    client = ElevenLabs(api_key=_S.elevenlabs_api_key)
    audio = client.text_to_speech.convert(
        voice_id=_S.elevenlabs_voice_id,
        text=text,
        model_id=_S.elevenlabs_model_id,
        output_format="pcm_16000",
    )
    return b"".join(audio)


async def _transcribe(pcm: bytes, *, language: str = "ja", overall_timeout: float = 20.0) -> str:
    """Stream PCM into the realtime STT, force a commit, and return the committed transcript."""
    from app.providers.elevenlabs_stt import get_elevenlabs_stt_realtime

    provider = get_elevenlabs_stt_realtime()
    assert provider is not None
    stt = await provider.connect(language=language, keyterms=None, vad_silence_secs=0.8)
    final = ""
    try:
        chunk = 8000  # bytes ≈ 0.25s @ 16kHz/16-bit mono
        for i in range(0, len(pcm), chunk):
            await stt.send_audio(base64.b64encode(pcm[i : i + chunk]).decode())
            await asyncio.sleep(0.02)
        await stt.commit()
        loop = asyncio.get_event_loop()
        deadline = loop.time() + overall_timeout
        while loop.time() < deadline:
            try:
                ev = await asyncio.wait_for(stt.events.get(), timeout=3.0)
            except asyncio.TimeoutError:
                break
            if ev["type"] == "final":
                final = ev.get("text", "")
                break
            if ev["type"] == "error":
                break
    finally:
        await stt.close()
    return final


async def test_stt_transcribes_tts_positive():
    """A clear synthesized Japanese phrase round-trips to a non-empty Japanese transcript."""
    pcm = _synth_pcm("おはようございます。")
    assert len(pcm) > 16000, "TTS produced too little PCM — check output_format"
    text = await _transcribe(pcm)
    assert text.strip(), "STT returned an empty transcript for clear speech"
    assert _JA.search(text), f"expected Japanese in transcript, got: {text!r}"


async def test_stt_silence_negative():
    """Silence yields no usable transcript — the STT must not hallucinate a turn."""
    silence = b"\x00\x00" * 16000  # ~1s of 16kHz/16-bit mono silence
    text = await _transcribe(silence, overall_timeout=8.0)
    assert text.strip() == "", f"expected empty transcript for silence, got: {text!r}"


@pytest.mark.skipif(not _S.gemini_api_key, reason="GEMINI_API_KEY required for the agent loop")
async def test_full_voice_loop():
    """Voice in -> STT -> agent (real Gemini) -> spoken reply -> TTS out. e2e without the FE."""
    from app.providers.elevenlabs_tts import get_elevenlabs_tts
    from app.services.tutor_graph import get_tutor_graph

    learner = await _transcribe(_synth_pcm("はじめまして。わたしはフェイです。"))
    assert learner.strip()

    inp = {
        "pending_text": learner, "history": [], "level": "beginner", "ui_lang": "en",
        "scenario_id": "jibun_shoukai", "lesson": None, "warm_vocab": [], "warm_grammar": [],
        "weak_points": [], "_goal": "greet and give your name", "_skip_side": False,
    }
    clauses: list[str] = []
    side: dict | None = None
    async for mode, chunk in get_tutor_graph().astream(inp, stream_mode=["custom", "values"]):
        if mode != "custom":
            continue
        if chunk["kind"] == "clause":
            clauses.append(chunk["text"])
        elif chunk["kind"] == "side":
            side = chunk
    reply = "".join(clauses)
    assert reply.strip(), "agent produced no spoken reply"
    assert _JA.search(reply), f"tutor reply should be Japanese, got: {reply!r}"
    assert side is not None  # the side-channel was produced (corrections/scaffold/goal_met)

    tts = get_elevenlabs_tts()
    assert tts is not None
    mp3, _cache_hit, _key = await tts.synthesize(clauses[0])
    assert mp3 and len(mp3) > 200, "TTS produced no audio for the tutor reply"


async def _run_graph_turn(graph, *, learner: str, history: list[dict], goal: str | None) -> tuple[str, dict | None]:
    """One real agent turn (text in -> spoken clauses + side out). Mirrors the service input shape."""
    inp = {
        "pending_text": learner, "history": history, "level": "beginner", "ui_lang": "en",
        "scenario_id": None, "lesson": None, "warm_vocab": [], "warm_grammar": [],
        "weak_points": [], "_goal": goal, "_skip_side": False,
    }
    clauses: list[str] = []
    side: dict | None = None
    async for mode, chunk in graph.astream(inp, stream_mode=["custom", "values"]):
        if mode != "custom":
            continue
        if chunk["kind"] == "clause":
            clauses.append(chunk["text"])
        elif chunk["kind"] == "side":
            side = chunk
    return "".join(clauses).strip(), side


@pytest.mark.skipif(not _S.gemini_api_key, reason="GEMINI_API_KEY required for the agent loop")
async def test_free_talk_multiturn_keeps_conversation_going():
    """A multi-turn FREE-TALK conversation through the real graph — proves the tutor doesn't dead-end
    (it keeps asking, grounded in the getting-to-know-you plan). PRINTS the full transcript so you
    can eyeball what the AI actually generated post-conversation (no LangSmith needed).

        RUN_TUTOR_LIVE=1 uv run pytest tests/tutor/test_tutor_live.py -k multiturn -v -s
    """
    from app.services.tutor_capability import FREE_TALK_PLAN, plan_for
    from app.services.tutor_graph import get_tutor_graph

    graph = get_tutor_graph()
    plan = plan_for(None, None)  # free talk now has a topic ladder (not empty)
    assert plan == FREE_TALK_PLAN

    learner_lines = [
        "はじめまして。わたしはフェイです。",        # name (Japanese)
        "とうきょうに すんでいます。",                # where from (Japanese)
        'I wanna say, "Yes, of course."',           # ENGLISH reach → must be TAUGHT (mode B), not ignored
        "アニメが すきです。",                        # a hobby (Japanese)
    ]
    history: list[dict] = []
    idx = 0
    print("\n=== FREE TALK (real Gemini) ===")
    for line in learner_lines:
        reply, side = await _run_graph_turn(graph, learner=line, history=history, goal=plan[idx] if idx < len(plan) else None)
        print(f"\nLearner: {line}\nTutor:   {reply}")
        assert reply, "tutor produced an empty reply (dead end)"
        assert side is not None
        # A mostly-English "I wanna say…" turn must be HELPED in English, not answered as if spoken.
        if "wanna say" in line:
            assert any(ch.isascii() and ch.isalpha() for ch in reply), \
                f"English 'how do you say' reach should be taught in {{ui_lang}}, got: {reply!r}"
        else:
            assert _JA.search(reply), f"tutor reply should be Japanese, got: {reply!r}"
        history.append({"role": "learner", "text": line})
        history.append({"role": "tutor", "text": reply})
        if side.get("goal_met"):
            idx = min(idx + 1, len(plan) - 1)

    tutor_replies = [h["text"] for h in history if h["role"] == "tutor"]
    # The tutor must keep the ball rolling — most turns end by inviting the learner to speak again.
    asked = sum(1 for r in tutor_replies if ("？" in r or "?" in r or "か" in r))
    print(f"\n[quality] {asked}/{len(tutor_replies)} tutor turns invited a reply")
    assert asked >= 2, f"tutor dead-ended too often; replies={tutor_replies}"
