"""RealtimeSttSession bridges ElevenLabs SDK callbacks → an asyncio event queue.

These guard the tricky bits: the SDK fires *sync* callbacks, the committed-segment text lives
under `transcript` (not `text`), and every event variant maps to the right queue shape that the
WS route forwards to the browser.
"""
import asyncio

import pytest
from elevenlabs import RealtimeEvents

from app.providers.elevenlabs_stt import RealtimeSttSession


class FakeConnection:
    """Captures `.on()` registrations so a test can fire SDK events synchronously."""

    def __init__(self) -> None:
        self.handlers: dict = {}

    def on(self, event, callback) -> None:
        self.handlers[event] = callback

    def fire(self, event, data: dict) -> None:
        self.handlers[event](data)


async def _drain(session: RealtimeSttSession) -> dict:
    # _put hops through loop.call_soon_threadsafe, so yield once before reading.
    await asyncio.sleep(0)
    return await asyncio.wait_for(session.events.get(), timeout=1)


@pytest.mark.asyncio
async def test_partial_then_committed_emit_partial_and_final():
    conn = FakeConnection()
    session = RealtimeSttSession(conn, asyncio.get_running_loop())

    conn.fire(RealtimeEvents.PARTIAL_TRANSCRIPT, {"text": "く"})
    conn.fire(RealtimeEvents.COMMITTED_TRANSCRIPT, {"transcript": "くち"})

    assert await _drain(session) == {"type": "partial", "text": "く"}
    assert await _drain(session) == {"type": "final", "text": "くち"}


@pytest.mark.asyncio
async def test_blank_partial_is_dropped_but_blank_final_passes():
    conn = FakeConnection()
    session = RealtimeSttSession(conn, asyncio.get_running_loop())

    conn.fire(RealtimeEvents.PARTIAL_TRANSCRIPT, {"text": ""})  # dropped
    conn.fire(RealtimeEvents.COMMITTED_TRANSCRIPT, {"transcript": ""})  # forwarded (terminal)

    assert await _drain(session) == {"type": "final", "text": ""}


@pytest.mark.asyncio
async def test_error_events_map_to_error_dict():
    conn = FakeConnection()
    session = RealtimeSttSession(conn, asyncio.get_running_loop())

    conn.fire(RealtimeEvents.QUOTA_EXCEEDED, {"error": "out of credits"})

    assert await _drain(session) == {"type": "error", "message": "out of credits"}
