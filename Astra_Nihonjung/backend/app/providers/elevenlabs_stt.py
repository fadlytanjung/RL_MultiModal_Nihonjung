"""ElevenLabs Scribe Speech-to-Text — one-shot (Scribe v2) + realtime VAD streaming.

Transcription is a **standalone capability**, deliberately decoupled from any one feature: the
kanji recall loop, the speaking translator, and AI-speaking all reuse it. Keys never reach the
browser (ADR-004): the client streams PCM to our WebSocket, which relays it here.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Literal

from elevenlabs import AudioFormat, CommitStrategy, ElevenLabs, RealtimeAudioOptions, RealtimeEvents

from app.core.config import get_settings

log = logging.getLogger(__name__)

# Supported transcription languages (kanji recall is "ja"; the translator/AI-speaking pick others).
LanguageCode = Literal["ja", "en", "id"]


class ElevenLabsStt:
    """One-shot Speech-to-Text (scribe_v2): a whole clip in, full transcript out."""

    def __init__(self, api_key: str, model_id: str = "scribe_v2") -> None:
        self.api_key = api_key
        self.model_id = model_id
        self._client: ElevenLabs | None = None

    def _get_client(self) -> ElevenLabs:
        if self._client is None:
            self._client = ElevenLabs(api_key=self.api_key)
        return self._client

    async def transcribe(
        self,
        audio_bytes: bytes,
        content_type: str,
        language: LanguageCode = "ja",
    ) -> tuple[str, dict]:
        """Transcribe a complete audio clip. Returns (text, metadata); "" for blank audio."""
        try:
            client = self._get_client()
            response = client.speech_to_text.convert(
                file=audio_bytes,
                model_id=self.model_id,
                language_code=language,
            )
            text = response.text or ""
            metadata = {
                "language": language,
                "model": self.model_id,
                "duration": getattr(response, "duration", None),
            }
            log.info("STT one-shot: %d chars, lang=%s, model=%s", len(text), language, self.model_id)
            return text, metadata
        except Exception as e:
            log.error("STT transcription failed: %s", e, exc_info=True)
            raise


class RealtimeSttSession:
    """A live transcription session bridging the ElevenLabs realtime socket to an asyncio queue.

    The SDK fires **synchronous** callbacks from its reader task (`_emit` does not await
    coroutines), so handlers must not be async. They simply drop a plain dict onto `events`,
    which the WebSocket route drains and forwards to the browser. Event shapes:

        {"type": "partial", "text": str}   # interim hypothesis, may change
        {"type": "final",   "text": str}   # VAD-committed (or manually committed) segment
        {"type": "error",   "message": str}
    """

    def __init__(self, connection, loop: asyncio.AbstractEventLoop) -> None:
        self._conn = connection
        self._loop = loop
        self.events: asyncio.Queue[dict] = asyncio.Queue()
        self._wire()

    def _put(self, event: dict) -> None:
        # Callbacks fire on the SDK reader task (same loop), but hop through the loop defensively.
        self._loop.call_soon_threadsafe(self.events.put_nowait, event)

    @staticmethod
    def _text(data: dict) -> str:
        return data.get("transcript") or data.get("text") or ""

    def _wire(self) -> None:
        def on_partial(data: dict) -> None:
            text = self._text(data)
            if text:
                self._put({"type": "partial", "text": text})

        def on_committed(data: dict) -> None:
            self._put({"type": "final", "text": self._text(data)})

        def on_error(data: dict) -> None:
            msg = data.get("error") or data.get("message") or str(data)
            self._put({"type": "error", "message": str(msg)})

        self._conn.on(RealtimeEvents.PARTIAL_TRANSCRIPT, on_partial)
        self._conn.on(RealtimeEvents.COMMITTED_TRANSCRIPT, on_committed)
        for ev in (
            RealtimeEvents.ERROR,
            RealtimeEvents.QUOTA_EXCEEDED,
            RealtimeEvents.TRANSCRIBER_ERROR,
            RealtimeEvents.RATE_LIMITED,
        ):
            self._conn.on(ev, on_error)

    async def send_audio(self, audio_base64: str) -> None:
        await self._conn.send({"audio_base_64": audio_base64})

    async def commit(self) -> None:
        """Force-commit the buffered segment (used on manual stop / max-duration cap)."""
        await self._conn.commit()

    async def close(self) -> None:
        try:
            await self._conn.close()
        except Exception:  # noqa: BLE001 — best-effort teardown; the socket may already be gone
            log.debug("STT realtime close raised", exc_info=True)


class ElevenLabsSttRealtime:
    """Opens VAD-driven realtime transcription sessions (scribe_v2_realtime).

    `CommitStrategy.VAD` lets the server detect end-of-speech and auto-commit a segment, which is
    what powers "speak then it stops itself" — no manual commit needed for the happy path.
    """

    def __init__(
        self,
        api_key: str,
        model_id: str = "scribe_v2_realtime",
        *,
        vad_silence_secs: float = 0.8,
    ) -> None:
        self.api_key = api_key
        self.model_id = model_id
        self.vad_silence_secs = vad_silence_secs
        self._client: ElevenLabs | None = None

    def _get_client(self) -> ElevenLabs:
        if self._client is None:
            self._client = ElevenLabs(api_key=self.api_key)
        return self._client

    async def connect(
        self,
        language: LanguageCode | None = "ja",
        keyterms: list[str] | None = None,
        *,
        vad_silence_secs: float | None = None,
        min_speech_ms: int = 50,
    ) -> RealtimeSttSession:
        """Open a VAD session. `keyterms` biases recognition toward an expected vocabulary
        (e.g. a kanji's candidate readings) — the single biggest accuracy lever for the very
        short, context-free utterances this is used for. It nudges, it doesn't force: clearly
        different audio still transcribes as what was actually said, so it can't fake a correct
        recall answer. `vad_silence_secs` overrides the default end-of-speech gate per call
        (the translator uses a longer one so mid-sentence pauses don't split a turn). `min_speech_ms`
        is the speech-onset gate: kanji recall keeps it low (50ms) so a short kana word isn't
        clipped, but a conversation raises it so breaths/clicks/noise don't false-trigger a turn.
        `language=None` → **auto-detect** (the tutor uses this so a learner can code-switch to
        English mid-sentence, e.g. "how do you say…", without the JA-locked model garbling it)."""
        options: RealtimeAudioOptions = {
            "model_id": self.model_id,
            "audio_format": AudioFormat.PCM_16000,
            "sample_rate": 16000,
            "commit_strategy": CommitStrategy.VAD,
            "vad_silence_threshold_secs": vad_silence_secs or self.vad_silence_secs,
            "min_speech_duration_ms": min_speech_ms,
        }
        if language is not None:
            options["language_code"] = language  # omit → ElevenLabs auto-detects the language
        if keyterms:
            # Bias toward each term in BOTH kana forms — a 訓 reading recorded as かさ and a 音
            # reading as サン both nudge recognition, the single biggest accuracy lever for the
            # very short, context-free utterances this is used for.
            from app.utils.japanese import to_hiragana, to_katakana

            expanded: list[str] = []
            seen: set[str] = set()
            for term in keyterms:
                for variant in (term, to_hiragana(term), to_katakana(term)):
                    if variant and variant not in seen:
                        seen.add(variant)
                        expanded.append(variant)
            options["keyterms"] = expanded[:20]
        client = self._get_client()
        connection = await client.speech_to_text.realtime.connect(options)
        return RealtimeSttSession(connection, asyncio.get_running_loop())


def get_elevenlabs_stt() -> ElevenLabsStt | None:
    s = get_settings()
    if not s.elevenlabs_api_key:
        return None
    return ElevenLabsStt(api_key=s.elevenlabs_api_key, model_id=s.elevenlabs_stt_model)


def get_elevenlabs_stt_realtime() -> ElevenLabsSttRealtime | None:
    s = get_settings()
    if not s.elevenlabs_api_key:
        return None
    return ElevenLabsSttRealtime(
        api_key=s.elevenlabs_api_key,
        model_id=s.elevenlabs_stt_realtime_model,
        vad_silence_secs=s.stt_vad_silence_secs,
    )
