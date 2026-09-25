"""ElevenLabs TTS for kanji reading playback (doc 31)."""
from __future__ import annotations

import asyncio
import hashlib
import logging

import httpx

from app.core.config import get_settings
from app.providers.storage import GcsStorage

log = logging.getLogger(__name__)


class ElevenLabsTts:
    def __init__(
        self,
        *,
        api_key: str,
        voice_id: str,
        model_id: str,
        use_gcs: bool = True,
        stability: float = 0.5,
        similarity_boost: float = 0.85,
        style: float = 0.0,
        use_speaker_boost: bool = True,
    ):
        self.api_key = api_key
        self.voice_id = voice_id
        self.model_id = model_id
        self.use_gcs = use_gcs
        self.stability = stability
        self.similarity_boost = similarity_boost
        self.style = style
        self.use_speaker_boost = use_speaker_boost
        self.gcs = GcsStorage() if use_gcs else None
        self._client = None

    def _get_client(self):
        """Lazy-initialize the ElevenLabs client."""
        if self._client is None:
            from elevenlabs.client import ElevenLabs

            self._client = ElevenLabs(api_key=self.api_key)
        return self._client

    @staticmethod
    def _speed_for(text: str) -> float:
        """Dynamic delivery speed (doc 31 §6.4). Short readings (one mora chain like て or
        ほん) drag at 1.0x, so speed them up; longer phrases stay natural. ElevenLabs accepts
        0.7–1.2; we clamp to that."""
        n = len(text.strip())
        if n <= 1:
            return 1.2
        if n <= 2:
            return 1.15
        if n <= 4:
            return 1.08
        return 1.0

    def _voice_settings(self, text: str, stability: float | None = None) -> dict[str, float | bool]:
        return {
            "stability": self.stability if stability is None else stability,
            "similarity_boost": self.similarity_boost,
            "style": self.style,
            "use_speaker_boost": self.use_speaker_boost,
            "speed": self._speed_for(text),
        }

    def _cache_key(self, text: str) -> str:
        # Voice settings are part of the audio identity — fold them into the hash so a settings
        # change (e.g. raising stability for clarity) busts stale cached clips instead of serving
        # the old mumbly take. Speed is derived from text but kept explicit if the curve changes.
        vs = self._voice_settings(text)
        sig = ":".join(f"{k}={vs[k]}" for k in sorted(vs))
        key = hashlib.sha256(
            f"{self.voice_id}:{self.model_id}:{sig}:{text}".encode()
        ).hexdigest()
        from datetime import datetime

        date_prefix = datetime.now().strftime("%Y_%m_%d")
        return f"tts/{date_prefix}/{key}.mp3"

    def _synthesize_blocking(
        self, text: str, previous_text: str | None = None, stability: float | None = None
    ) -> bytes:
        """The actual ElevenLabs SDK call. SYNCHRONOUS (the SDK does blocking HTTP and returns a
        blocking generator), so callers MUST run it off the event loop (`asyncio.to_thread`) —
        otherwise it freezes the whole loop for the duration of the synthesis, stalling every other
        task (STT pump, WS receive, timers). This was the AI Tutor's "thinking too long" stall.

        `previous_text` gives the model the text spoken just before this chunk so consecutive chunks
        share prosody (the fix for clause-by-clause audio sounding stitched from different takes —
        ElevenLabs best practice). `stability` overrides the configured value per call."""
        client = self._get_client()
        kwargs: dict = {
            "voice_id": self.voice_id,
            "text": text,
            "model_id": self.model_id,
            "voice_settings": self._voice_settings(text, stability),
        }
        if previous_text:
            kwargs["previous_text"] = previous_text[-400:]  # recent context is enough; keep it bounded
        response = client.text_to_speech.convert(**kwargs)
        data = b"".join(response)  # the SDK yields a generator of byte chunks
        log.info("TTS synthesis: %d chars, voice=%s, model=%s", len(text), self.voice_id, self.model_id)
        return data

    async def synthesize(
        self,
        text: str,
        *,
        gcs_key: str | None = None,
        use_cache: bool = True,
        previous_text: str | None = None,
        stability: float | None = None,
    ) -> tuple[bytes, bool, str | None]:
        """Return (mp3_bytes, cache_hit, gcs_key).

        When `gcs_key` is given, that exact object is used for both the cache lookup and the upload
        — a **stable, date-independent** key (e.g. a translator turn's audio, which must stay
        fetchable on later days for history replay). Otherwise a content hash under *today's* date
        is used (the kanji reading cache). The returned key tells the caller where the clip lives
        so it can mint a signed URL for it later.

        `use_cache=False` skips the GCS read+write entirely — for **conversational** audio (the AI
        Tutor), where every clause is unique and ephemeral, the cache always misses, so the lookup
        (signed-url + GET 404) and the upload are pure latency on the critical path. The synthesis
        itself always runs in a worker thread so it never blocks the event loop."""
        key = gcs_key or self._cache_key(text)
        cache = use_cache and self.use_gcs
        if cache and self.gcs:
            # Try to get from GCS cache
            try:
                url = await self.gcs.signed_url(key, expiration=3600)
                async with httpx.AsyncClient(timeout=60.0) as client:
                    resp = await client.get(url)
                    if resp.status_code == 200:
                        return resp.content, True, key
            except Exception:
                # Fall through to synthesis if GCS fails
                pass

        # Synthesize new audio using ElevenLabs SDK — OFF the event loop (see _synthesize_blocking).
        try:
            data = await asyncio.to_thread(self._synthesize_blocking, text, previous_text, stability)
        except Exception as e:
            log.error("TTS synthesis failed: %s", e, exc_info=True)
            raise

        # Upload to GCS if enabled (skipped when caching is off)
        if cache and self.gcs:
            try:
                await self.gcs.upload(key, data, "audio/mpeg")
            except Exception:
                # Continue even if upload fails
                pass

        return data, False, key


def get_elevenlabs_tts() -> ElevenLabsTts | None:
    s = get_settings()
    if not s.elevenlabs_api_key:
        return None
    use_gcs = bool(s.gcs_bucket)
    return ElevenLabsTts(
        api_key=s.elevenlabs_api_key,
        voice_id=s.elevenlabs_voice_id,
        model_id=s.elevenlabs_model_id,
        use_gcs=use_gcs,
        stability=s.elevenlabs_stability,
        similarity_boost=s.elevenlabs_similarity_boost,
        style=s.elevenlabs_style,
        use_speaker_boost=s.elevenlabs_use_speaker_boost,
    )
