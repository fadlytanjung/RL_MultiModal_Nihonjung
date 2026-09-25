"""Kanji study + LLM explain (doc 31) — LangGraph over LLMProvider.structured."""
from __future__ import annotations

import json
import logging
import uuid
from typing import TypedDict

from langgraph.graph import END, StateGraph

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.providers.llm import LLMProvider, is_rate_limited, usage_from_raw
from app.prompts import render
from app.repositories.content_repo import ContentRepo
from app.repositories.llm_cache_repo import LlmCacheRepo
from app.models import Kanji
from app.schemas.kanji import (
    PROMPT_VERSION,
    KanjiExplainOut,
    KanjiStudyOut,
    VocabStudyRow,
)
from app.services.quota_service import QuotaService

log = logging.getLogger(__name__)

# Sentinel "owner" of shared (cross-user) cache rows: the explain payload is user-independent, so it
# lives under one fixed id keyed by (char, ui_lang) rather than per user. The llm_cache table has no
# FK on user_id, so a nil UUID is a safe, self-documenting "not a real user" marker.
SHARED_EXPLAIN_UID = uuid.UUID("00000000-0000-0000-0000-000000000000")


class ExplainState(TypedDict, total=False):
    char: str
    ui_lang: str
    user_id: uuid.UUID
    kanji_row: dict
    compounds_json: str
    rag_excerpt: str
    draft: KanjiExplainOut | None
    usage: tuple[int, int]  # (input_tokens, output_tokens) from the LLM call


def _primary_reading(kanji: Kanji) -> str | None:
    for lst in (list(kanji.kun_yomi or []), list(kanji.on_yomi or [])):
        if lst and (r := (lst[0] or "").strip()):
            return r
    return None


def _section_label(lesson: int | None) -> str | None:
    if lesson is None:
        return None
    return f"Lesson {lesson}"


def _vocab_rows(vocab_list) -> list[VocabStudyRow]:
    rows: list[VocabStudyRow] = []
    for v in vocab_list:
        rows.append(
            VocabStudyRow(
                surface=v.surface,
                reading=v.reading,
                furigana=v.reading,
                gloss_id=v.gloss_id,
                gloss_en=v.gloss_en,
                lesson=v.lesson,
                section_label=_section_label(v.lesson),
                locked=False,
                from_library=True,
            )
        )
    return rows


class KanjiExplainService:
    def __init__(
        self,
        content: ContentRepo,
        quota: QuotaService,
        cache: LlmCacheRepo,
        settings: Settings | None = None,
    ):
        self.content = content
        self.quota = quota
        self.cache = cache
        self.settings = settings or get_settings()
        self._graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(ExplainState)
        g.add_node("load_context", self._node_load_context)
        g.add_node("generate", self._node_generate)
        g.set_entry_point("load_context")
        g.add_edge("load_context", "generate")
        g.add_edge("generate", END)
        return g.compile()

    async def _node_load_context(self, state: ExplainState) -> ExplainState:
        char = state["char"]
        kanji = await self.content.get_kanji(char)
        if kanji is None:
            raise AppError("not_found", 404, "Kanji not found")
        vocab = await self.content.vocab_for_kanji(char, limit=8)
        compounds = [
            {
                "surface": v.surface,
                "reading": v.reading,
                "gloss_id": v.gloss_id,
                "gloss_en": v.gloss_en,
                "lesson": v.lesson,
            }
            for v in vocab
        ]
        return {
            **state,
            "kanji_row": {
                "char": kanji.char,
                "on_yomi": list(kanji.on_yomi or []),
                "kun_yomi": list(kanji.kun_yomi or []),
                "meaning_id": kanji.meaning_id,
                "meaning_en": kanji.meaning_en,
                "mnemonic": kanji.mnemonic,
                "strokes": kanji.strokes,
            },
            "compounds_json": json.dumps(compounds, ensure_ascii=False),
            "rag_excerpt": "",
        }

    async def _node_generate(self, state: ExplainState) -> ExplainState:
        k = state["kanji_row"]
        ui_lang = state.get("ui_lang", "en")
        prompt = render(
            "kanji_explain",
            char=k["char"],
            on_yomi=", ".join(k["on_yomi"]) or "—",
            kun_yomi=", ".join(k["kun_yomi"]) or "—",
            meaning_id=k.get("meaning_id") or "—",
            meaning_en=k.get("meaning_en") or "—",
            mnemonic=k.get("mnemonic") or "—",
            compounds_json=state["compounds_json"],
            rag_excerpt=state.get("rag_excerpt") or "",
            ui_lang=ui_lang,
        )
        model = LLMProvider.structured(KanjiExplainOut, include_raw=True)
        result = await model.ainvoke(prompt)
        draft = result["parsed"]
        in_tok, out_tok = usage_from_raw(result.get("raw"))
        if in_tok == 0 and out_tok == 0:  # provider omitted usage → conservative estimate
            in_tok, out_tok = max(1, len(prompt) // 4), 400
        has_vocab = state.get("compounds_json", "[]") not in ("[]", "")
        has_rag = bool(state.get("rag_excerpt"))
        hint_parts = []
        if k["kun_yomi"]:
            hint_parts.append(f"訓 {k['kun_yomi'][0]}")
        if k["on_yomi"]:
            hint_parts.append(f"音 {k['on_yomi'][0]}")
        reading_hint = draft.reading_hint or " · ".join(hint_parts) or draft.speak_text
        meaning = k.get("meaning_id") or k.get("meaning_en") or "—"
        lang = state.get("ui_lang", "en")
        defaults: dict = {
            "char": k["char"],
            "reading_hint": reading_hint,
            "prompt_version": PROMPT_VERSION,
            "grounded": has_rag or has_vocab,
            "strokes": k.get("strokes"),  # authoritative DB value, never the LLM's guess
        }
        if not getattr(draft, "headline", None):
            defaults["headline"] = f"📖 {k['char']}"
        if not getattr(draft, "meaning_summary", None):
            defaults["meaning_summary"] = meaning
        if not getattr(draft, "mnemonic", None):
            defaults["mnemonic"] = k.get("mnemonic") or (
                "Ingat bentuk dan bacaannya dengan latihan singkat."
                if lang == "id"
                else "Remember the shape and reading with quick practice."
            )
        if not getattr(draft, "reading_guide", None):
            defaults["reading_guide"] = draft.explanation or meaning
        draft = draft.model_copy(update=defaults)
        return {**state, "draft": draft, "usage": (in_tok, out_tok)}

    async def study(self, char: str) -> KanjiStudyOut:
        kanji = await self.content.get_kanji(char)
        if kanji is None:
            raise AppError("not_found", 404, "Kanji not found")
        vocab = await self.content.vocab_for_kanji(char, limit=3)
        rows = _vocab_rows(vocab)
        return KanjiStudyOut(
            char=kanji.char,
            on_yomi=list(kanji.on_yomi or []),
            kun_yomi=list(kanji.kun_yomi or []),
            primary_reading=_primary_reading(kanji),
            meaning_id=kanji.meaning_id,
            meaning_en=kanji.meaning_en,
            strokes=kanji.strokes,
            rows=rows,
        )

    async def explain(self, uid: uuid.UUID, char: str, *, ui_lang: str) -> KanjiExplainOut:
        # Shared, durable 7-day cache (doc 31 §7.5): the explanation depends only on shared content
        # (the glyph + its compounds), never on the caller, so it is keyed by (char, ui_lang) and
        # stored under a sentinel id — one cold LLM call serves every user across every device for
        # the TTL window. (The cold-call token cost is still metered to whoever triggers it.)
        key = f"kanji_explain:{char}:{ui_lang}:{PROMPT_VERSION}"
        cached = await self.cache.get(SHARED_EXPLAIN_UID, key)
        if cached is not None:
            return KanjiExplainOut.model_validate(cached).model_copy(update={"cached": True})

        await self.quota.pre_check(uid, "tokens")
        try:
            final = await self._graph.ainvoke(
                {"char": char, "ui_lang": ui_lang, "user_id": uid}
            )
        except AppError:
            raise  # e.g. 404 unknown glyph from load_context — pass through unchanged
        except Exception as exc:  # noqa: BLE001 — classify upstream failures into a clean envelope
            if is_rate_limited(exc):
                raise AppError(
                    "service_unavailable",
                    503,
                    "The AI is busy right now — please try again in a moment.",
                ) from exc
            raise
        draft = final.get("draft")
        if draft is None:
            raise AppError("internal", 500, "Explain generation failed")
        in_tok, out_tok = final.get("usage", (0, 0))
        await self.quota.record_tokens(
            uid,
            in_tok,
            out_tok,
            operation="kanji_explain",
            model=self.settings.gemini_model,
            meta={"char": char, "ui_lang": ui_lang},
        )
        # Lazily enrich the content library: persist the generated samples so this kanji gains
        # stored examples for the SRS card + future explains. Best-effort — never break explain.
        try:
            await self.content.add_explain_examples(
                char,
                sample_words=draft.sample_words,
                sample_sentences=draft.sample_sentences,
                ui_lang=ui_lang,
            )
        except Exception:  # noqa: BLE001 — enrichment is a side benefit, not the response
            log.warning("explain example persistence failed for %s", char, exc_info=True)
        await self.cache.put(
            SHARED_EXPLAIN_UID,
            key,
            draft.model_dump(mode="json"),
            self.settings.explain_cache_ttl_seconds,
        )
        return draft
