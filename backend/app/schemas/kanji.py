"""Kanji DTOs — detail, study sheet, strokes, explain (api-contract §7)."""
from pydantic import BaseModel, Field

from app.schemas.srs import KanjiExampleOut

PROMPT_VERSION = "kanji_explain_v4"


class ExplainIn(BaseModel):
    ui_lang: str = "en"


class VocabStudyRow(BaseModel):
    surface: str
    reading: str
    furigana: str | None = None
    gloss_id: str | None = None
    gloss_en: str | None = None
    lesson: int | None = None
    section_label: str | None = None
    locked: bool = False
    from_library: bool = True


class KanjiStudyOut(BaseModel):
    char: str
    on_yomi: list[str] = Field(default_factory=list)
    kun_yomi: list[str] = Field(default_factory=list)
    primary_reading: str | None = None
    meaning_id: str | None = None
    meaning_en: str | None = None
    strokes: int | None = None
    rows: list[VocabStudyRow] = Field(default_factory=list)


class KanjiStrokesOut(BaseModel):
    """hanzi-writer-shaped stroke data for the PWA writer (doc 45). `strokes`/`medians` are in
    hanzi-writer's ~1024 y-up box; `source` records where the row came from."""

    char: str
    strokes: list[str]
    medians: list[list[list[int]]]
    rad_strokes: list[int] | None = None
    source: str = "hanzi-writer"  # hanzi-writer | kanjivg | manual


class SourceChipOut(BaseModel):
    label: str
    source_id: str | None = None


class SampleWordOut(BaseModel):
    surface: str
    reading: str
    romaji: str = ""  # spaced, word-by-word (doc 31 §7.5) — client renders verbatim
    gloss: str
    icon: str = "📘"


class SampleSentenceOut(BaseModel):
    ja: str
    furigana: str | None = None
    romaji: str = ""  # spaced + sentence-cased (doc 31 §7.5) — client renders verbatim
    gloss: str
    icon: str = "💬"


class KanjiExplainOut(BaseModel):
    char: str
    reading_hint: str
    speak_text: str
    speak_label: str | None = None
    headline: str
    meaning_summary: str
    mnemonic: str
    reading_guide: str
    strokes: int | None = None  # injected from the kanji row (DB), not the LLM
    sample_words: list[SampleWordOut] = Field(default_factory=list)
    sample_sentences: list[SampleSentenceOut] = Field(default_factory=list)
    explanation: str = ""
    usage_notes: str | None = None
    examples: list[KanjiExampleOut] = Field(default_factory=list)
    grounded: bool = True
    sources: list[SourceChipOut] = Field(default_factory=list)
    prompt_version: str = PROMPT_VERSION
    cached: bool = False


class KanjiOut(BaseModel):
    char: str
    on_yomi: list[str] = Field(default_factory=list)
    kun_yomi: list[str] = Field(default_factory=list)
    meaning_id: str | None = None
    meaning_en: str | None = None
    strokes: int | None = None
    mnemonic: str | None = None
    examples: list[KanjiExampleOut] = Field(default_factory=list)
