"""Provider tests for ElevenLabs TTS — the two fixes behind the AI Tutor's "thinking too long".

1. Synthesis runs OFF the event loop (`asyncio.to_thread`), so a blocking SDK call can't freeze
   the realtime loop (STT pump / WS receive / timers) while a clause synthesizes.
2. `use_cache=False` skips the GCS read+write entirely (conversational clauses are unique +
   ephemeral, so the round-trip is pure latency / always a 404 miss).

No network, no keys: the ElevenLabs SDK client is replaced with a blocking fake.
"""
import asyncio
import time

from app.providers.elevenlabs_tts import ElevenLabsTts


class _BlockingTextToSpeech:
    """Mimics the SDK: a SYNCHRONOUS convert() that blocks, returning a generator of byte chunks."""

    def __init__(self, sleep: float) -> None:
        self._sleep = sleep

    def convert(self, **_kwargs):
        time.sleep(self._sleep)  # blocking I/O, just like the real SDK
        return iter([b"AU", b"DIO"])


class _BlockingClient:
    def __init__(self, sleep: float = 0.2) -> None:
        self.text_to_speech = _BlockingTextToSpeech(sleep)


async def test_synthesize_runs_off_event_loop(monkeypatch):
    """The blocking SDK call must NOT freeze the loop — a concurrent ticker keeps advancing while
    synthesis is in flight (this is the fix for the tutor's per-clause stalls)."""
    tts = ElevenLabsTts(api_key="k", voice_id="v", model_id="m", use_gcs=False)
    monkeypatch.setattr(tts, "_get_client", lambda: _BlockingClient(sleep=0.2))

    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        for _ in range(60):
            await asyncio.sleep(0.01)
            ticks += 1

    t = asyncio.create_task(ticker())
    await asyncio.sleep(0)  # let the ticker start before we synthesize
    data, cache_hit, _key = await tts.synthesize("hello")
    ticks_during_synth = ticks  # captured the instant synth returned
    await t

    assert data == b"AUDIO"
    assert cache_hit is False
    # If synthesis had blocked the loop, the ticker could not have advanced during the 0.2s synth.
    assert ticks_during_synth >= 5, f"event loop was blocked during synthesis (ticks={ticks_during_synth})"


async def test_synthesize_skips_gcs_when_cache_disabled(monkeypatch):
    """`use_cache=False` does NO GCS read/write; `use_cache=True` still uses the cache (read→miss→upload)."""
    tts = ElevenLabsTts(api_key="k", voice_id="v", model_id="m", use_gcs=True)
    monkeypatch.setattr(tts, "_get_client", lambda: _BlockingClient(sleep=0.0))

    calls: list[str] = []

    class FakeGcs:
        async def signed_url(self, *_a, **_k):
            calls.append("signed_url")
            raise RuntimeError("no network in tests")  # forces the cache-miss fall-through, no real GET

        async def upload(self, *_a, **_k):
            calls.append("upload")

    tts.gcs = FakeGcs()  # type: ignore[assignment]

    data, cache_hit, _key = await tts.synthesize("ephemeral clause", use_cache=False)
    assert data == b"AUDIO" and cache_hit is False
    assert calls == [], "tutor path must not touch GCS at all"

    await tts.synthesize("cacheable reading", use_cache=True)
    assert calls == ["signed_url", "upload"], "cached path reads then writes GCS"
