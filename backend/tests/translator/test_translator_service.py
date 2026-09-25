"""Unit tests for the voice translator — direction resolution + checkpointed transcript."""
import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.schemas.translator import TranslationOut, TurnLangs, resolve_turn
from app.services import translator_service as ts


def test_resolve_turn_directions():
    # Counterpart speaks Japanese → translate to the user's language.
    assert resolve_turn("ja", "id") == TurnLangs(source="ja", target="id")
    assert resolve_turn("ja", "en") == TurnLangs(source="ja", target="en")
    # User speaks their language → translate to Japanese.
    assert resolve_turn("id", "id") == TurnLangs(source="id", target="ja")
    assert resolve_turn("en", "id") == TurnLangs(source="en", target="ja")
    # Unknown ui_lang falls back to a sane non-JP target.
    assert resolve_turn("ja", "xx").target in ("id", "en")


class _FakeModel:
    """Stand-in for LLMProvider.structured(...)— echoes a fixed translation."""

    def __init__(self, text: str):
        self._text = text

    async def ainvoke(self, _prompt):
        return {"parsed": TranslationOut(translated_text=self._text, romaji=None), "raw": None}


@pytest.mark.asyncio
async def test_translate_graph_appends_transcript(monkeypatch):
    """Each turn appends a TurnRecord to the checkpointed transcript (meeting-style), keyed by
    thread_id, so the running conversation accumulates across turns."""
    monkeypatch.setattr(
        ts.LLMProvider, "structured", classmethod(lambda cls, schema, **kw: _FakeModel("Selamat datang"))
    )
    graph = ts.build_translator_graph(MemorySaver())
    cfg = {"configurable": {"thread_id": "sess-1"}}

    s1 = await graph.ainvoke(
        {"pending_text": "いらっしゃいませ", "speaker": "counterpart", "source": "ja", "target": "id"},
        config=cfg,
    )
    assert len(s1["transcript"]) == 1
    assert s1["transcript"][0]["speaker"] == "counterpart"
    assert s1["transcript"][0]["translated_text"] == "Selamat datang"

    s2 = await graph.ainvoke(
        {"pending_text": "ありがとう", "speaker": "counterpart", "source": "ja", "target": "id"},
        config=cfg,
    )
    # The reducer appended a 2nd turn to the SAME thread (persisted across invocations).
    assert len(s2["transcript"]) == 2
    assert [t["source_text"] for t in s2["transcript"]] == ["いらっしゃいませ", "ありがとう"]


@pytest.mark.asyncio
async def test_translate_graph_threads_are_isolated(monkeypatch):
    monkeypatch.setattr(
        ts.LLMProvider, "structured", classmethod(lambda cls, schema, **kw: _FakeModel("x"))
    )
    graph = ts.build_translator_graph(MemorySaver())
    await graph.ainvoke(
        {"pending_text": "a", "speaker": "user", "source": "id", "target": "ja"},
        config={"configurable": {"thread_id": "A"}},
    )
    sB = await graph.ainvoke(
        {"pending_text": "b", "speaker": "user", "source": "id", "target": "ja"},
        config={"configurable": {"thread_id": "B"}},
    )
    assert len(sB["transcript"]) == 1  # thread B doesn't see thread A's turn


@pytest.mark.asyncio
async def test_hints_off_by_default_does_no_retrieval(monkeypatch):
    """Faithful-first: with RAG disabled the hints node returns [] and never touches retrieval."""
    called = False

    async def _boom(*a, **k):
        nonlocal called
        called = True
        raise AssertionError("retrieval must not run when RAG is off")

    monkeypatch.setattr("app.services.retrieval_service.search", _boom)
    out = await ts._node_hints({"pending_text": "Good afternoon.", "source": "en", "target": "ja"})
    assert out == {"hints": []}
    assert called is False


@pytest.mark.asyncio
async def test_hints_extracts_material_snippets_when_enabled(monkeypatch):
    """When enabled, the node turns retrieved chunks into short, deduped phrasing hints — and a
    retrieval failure degrades to no hints (never breaks the turn)."""
    patched = ts.get_settings().model_copy(
        update={"translator_rag_enabled": True, "translator_hint_k": 3}
    )
    monkeypatch.setattr(ts, "get_settings", lambda: patched)

    async def _fake_search(text, *, limit, lang):
        assert lang == "ja"
        return [
            {"payload": {"text": "こんにちは。 げんきですか。"}},
            {"payload": {"text": "こんにちは。 げんきですか。"}},  # dup → collapsed
            {"payload": {"text": ""}},  # empty → skipped
        ]

    monkeypatch.setattr("app.services.retrieval_service.search", _fake_search)
    out = await ts._node_hints({"pending_text": "Good afternoon.", "source": "en", "target": "ja"})
    assert out == {"hints": ["こんにちは。 げんきですか。"]}

    async def _raise(*a, **k):
        raise RuntimeError("qdrant down")

    monkeypatch.setattr("app.services.retrieval_service.search", _raise)
    out = await ts._node_hints({"pending_text": "hi", "source": "en", "target": "ja"})
    assert out == {"hints": []}
