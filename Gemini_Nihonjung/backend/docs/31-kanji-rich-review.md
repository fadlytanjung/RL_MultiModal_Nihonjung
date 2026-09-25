# backend/31 — Kanji Rich Review (production check, TTS, explain, stroke data)

> Extends the SRS kanji loop (F3/F4/F5) with **active recall before reveal**: typed kana
> (romaji→hiragana), optional voice, pronunciation playback, LLM-grounded explain, and
> stroke-order metadata. Builds on [`24-srs-fsrs-service.md`](24-srs-fsrs-service.md),
> [`14-rest-srs-reader.md`](14-rest-srs-reader.md), and the shared contract
> [`10-api-contract.md`](10-api-contract.md) §7.1. Frontend UX is specified in
> [`../../frontend/docs/27-feature-kanji-rich-review.md`](../../frontend/docs/27-feature-kanji-rich-review.md).

> **Scope:** this doc covers **server** behaviour only. Stroke animation renders client-side
> via [Hanzi Writer](https://hanziwriter.org/demo.html) + KanjiVG (no stroke SVG served by
> the api). [dmak](https://github.com/mbilbille/dmak) is **not** adopted — it depends on legacy
> Raphael.js; Hanzi Writer is the maintained CJK stroke library with quiz mode.

---

## 1. Review phases (state machine)

Every kanji card review follows four phases. The learner **never** self-rates before attempting
recall (except an explicit “I don’t know → reveal” escape hatch).

```mermaid
flowchart LR
    recall["1 Recall - type or speak"] --> check["2 Check - server normalizes"]
    check --> reveal["3 Reveal - readings meaning mnemonic"]
    reveal --> rate["4 Rate - FSRS Again Hard Good Easy"]
    recall --> skip["Skip - reveal without check"]
    skip --> reveal
```

| Phase | Server | Metered |
|-------|--------|---------|
| Recall | optional client-only romaji→kana | — |
| Check | `POST /srs/check` | — |
| Reveal | payload already in `/srs/due` | — |
| Audio | `GET /kanji/{char}/speak` | ElevenLabs credits; **server + client cache** |
| Skip | `POST /srs/recall/skip` | — |
| Explain | `POST /kanji/{char}/explain` | **yes** (tokens) |
| Rate | `POST /srs/review` | — |

**Rating is always learner-chosen** after reveal — even when the production check was wrong.
Recall outcomes are persisted **before** FSRS rating (see §1.1). FSRS scheduling is unchanged.

### 1.1 Per-user kanji recall history (`kanji_recall_events`)

Every check, wrong answer, or skip writes one row — full history per user × kanji.

```sql
-- one migration file: kanji_recall_events
CREATE TABLE kanji_recall_events (
    id              uuid PRIMARY KEY,
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    card_id         uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    kanji_char      text NOT NULL REFERENCES kanji(char) ON DELETE CASCADE,
    outcome         text NOT NULL,   -- 'correct' | 'wrong' | 'skipped'
    answer_text     text,            -- what the learner typed/spoke; NULL when skipped
    expected_json   jsonb,           -- acceptable readings at attempt time
    mode            text NOT NULL DEFAULT 'production',  -- production | spoken
    reviewed_at     timestamptz NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_kanji_recall_user_char ON kanji_recall_events (user_id, kanji_char, reviewed_at DESC);
CREATE INDEX ix_kanji_recall_user_time ON kanji_recall_events (user_id, reviewed_at DESC);
```

| When | Handler | `outcome` |
|------|---------|-----------|
| `POST /srs/check` correct | check | `correct` |
| `POST /srs/check` wrong | check | `wrong` |
| `POST /srs/recall/skip` | skip | `skipped` |

`POST /srs/review` still writes `review_logs` (FSRS rating). Dashboard weak-kanji queries
join `kanji_recall_events` (recent wrong/skipped) with latest `review_logs`.

```python
# app/schemas/srs.py
class RecallSkipIn(BaseModel):
    card_id: UUID
    reviewed_at: datetime
```

---

## 2. Readings payload (on/kun on separate lines)

`KanjiBack` in due items and `KanjiOut` **must** expose readings as two arrays (already in
schema); handlers additionally return display hints:

```python
# app/schemas/srs.py — additive fields on KanjiBack
class KanjiBack(BaseModel):
    char: str
    on_yomi: list[str] = Field(default_factory=list)   # katakana, e.g. ["ロン"]
    kun_yomi: list[str] = Field(default_factory=list) # hiragana, e.g. ["ああ"]
    primary_reading: str | None = None                  # best guess for TTS default
    meaning_id: str | None = None
    meaning_en: str | None = None
    mnemonic: str | None = None
    strokes: int | None = None
    examples: list[KanjiExampleOut] = Field(default_factory=list)
```

`primary_reading` = first kun if any, else first on converted to hiragana — used as TTS
default when the client omits `reading`.

---

## 3. Production check (`POST /srs/check`)

Lightweight, **no FSRS write**. Validates typed or STT-heard reading against the card’s
kanji row before the client flips to reveal.

```python
# app/schemas/srs.py
class CheckIn(BaseModel):
    card_id: UUID
    answer: str                              # hiragana/katakana (client converts romaji)
    mode: Literal["production", "spoken"] = "production"

class CheckOut(BaseModel):
    correct: bool
    normalized_answer: str                   # what we compared
    expected: list[str]                      # acceptable readings (normalized)
    primary_reading: str | None = None       # for highlight on reveal
```

```python
# app/services/srs_service.py
async def check(self, uid, *, card_id, answer, mode) -> CheckOut:
    card = await self.repo.get_card(uid, card_id)
    if card is None or card.ref_kanji is None:
        raise AppError("not_found", 404, "Card not found")
    kanji = await self.content.get_kanji(card.ref_kanji)
    expected = self._expected_readings(kanji)
    normalized = normalize_reading(answer)
    ok = normalized in {normalize_reading(r) for r in expected}
    return CheckOut(
        correct=ok,
        normalized_answer=normalized,
        expected=expected,
        primary_reading=self._primary_reading(kanji),
    )
```

### Normalization rules (`app/utils/japanese.py`)

| Rule | Example |
|------|---------|
| Katakana → hiragana | `ロン` → `ろん` |
| Strip spaces / middle dot | `ほ ん` → `ほん` |
| Long vowel tolerant | `おう` ≈ `おお` (configurable alias table) |
| Case-insensitive romaji **not** on server | client sends kana only |

Voice path: client opens a **standalone** STT stream (`WS /stt/stream`, contract §6.6 — pure
transcription, decoupled from checking and reused by the translator / AI-speaking; provider notes
in [`34`](34-voice-translator-pipeline.md)). Server-side VAD auto-commits when the speaker pauses
(or the learner taps stop; 30s cap), then the client **auto-posts** the transcript to `/srs/check`
with `mode=spoken` — speaking is one tap (speak → auto-stop → check → reveal), the learner never
presses Check separately
([FE 27 §5a](../../frontend/docs/27-feature-kanji-rich-review.md)). The check writes a
`kanji_recall_events` row with `mode='spoken'`, so voice misses feed the personalized deck
([doc 32](32-kanji-due-personalization.md)) just like typed ones. Full FSRS spoken review
(F5) still uses `POST /srs/review mode=spoken` after rating.

---

## 4. Updated review write (`POST /srs/review`)

Add optional recall metadata (for logs / dashboard weak-points):

```python
class ReviewIn(BaseModel):
    card_id: UUID
    rating: Rating
    reviewed_at: datetime
    mode: Literal["recognition", "production", "spoken"] = "production"  # default shifts
    spoken_reading: str | None = None
    production_answer: str | None = None     # kana typed before reveal
    production_correct: bool | None = None     # from /srs/check; client echoes
    elapsed_ms: int | None = None
```

`review_logs.production_correct` and `spoken_correct` are persisted; FSRS math unchanged.

---

## 5. Reading suggestions (`GET /kanji/suggest`)

Debounced autocomplete while the learner types kana. **DB-only**, no LLM.

```python
# app/routers/kanji.py
@router.get("/kanji/suggest")
async def suggest(
    user: CurrentUserDep,
    session: SessionDep,
    q: str = Query(..., min_length=1, max_length=20),
    limit: int = Query(8, ge=1, le=20),
    scope: Literal["deck", "library"] = "deck",
) -> KanjiSuggestOut:
    ...
```

```jsonc
// 200
{ "items": [
  { "char": "本", "reading": "ほん", "match": "prefix", "in_deck": true },
  { "char": "本当", "reading": "ほんとう", "match": "prefix", "in_deck": false }
]}
```

- **`scope=deck`:** filter to kanji the user already has cards for (dictation within session).
- **`scope=library`:** all enriched kanji whose normalized reading prefix-matches `q`.
- Index: GIN/trigram on normalized reading columns (future migration) — MVP uses
  `LIKE`/`starts_with` on materialized reading text in `kanji`.

---

## 6. Pronunciation audio — ElevenLabs (Frieren voice)

**ADR:** kanji playback uses **ElevenLabs** via `app/providers/elevenlabs_tts.py` — not Gemini
TTS. Keys live only in backend (`ELEVENLABS_API_KEY`, ADR-004).

### 6.1 What gets spoken

The TTS request speaks **only the reading phrase** — never the full LLM explanation paragraph.

| Source | `text` sent to ElevenLabs |
|--------|---------------------------|
| After explain | `KanjiExplainOut.speak_text` (e.g. `ほん`) |
| Fallback | `primary_reading` from kanji row |
| Per-reading tap | explicit `reading` query param |

`speak_text` is chosen by the LLM (short kana, one mora chain) so Frieren reads how to
**pronounce** the kanji, not a lesson essay.

### 6.2 Voice configuration

```python
# app/core/config.py
elevenlabs_api_key: str = ""
elevenlabs_voice_id: str = "P5Run1z7Rifmv8XMQd6G"   # Frieren — default for all kanji speak
elevenlabs_model_id: str = "eleven_multilingual_v2"
```

```python
# app/providers/elevenlabs_tts.py
from elevenlabs.client import ElevenLabs

class ElevenLabsTtsProvider:
    async def synthesize(self, text: str) -> bytes:
        client = ElevenLabs(api_key=settings.elevenlabs_api_key)
        return client.text_to_speech.convert(
            text=text,
            voice_id=settings.elevenlabs_voice_id,
            model_id=settings.elevenlabs_model_id,
            output_format="mp3_44100_128",
        )
```

### 6.3 Cache (avoid repeat credits)

Two layers:

1. **Server (GCS or Postgres bytea):** key `tts/{voice_id}/{sha256(normalize(text))}.mp3`
   — on hit, return bytes without calling ElevenLabs.
2. **Client (IndexedDB):** same key in `kanji-audio` store — second play in-session is free.

```python
@router.get("/kanji/{char}/speak")
async def kanji_speak(
    char: str,
    user: CurrentUserDep,
    session: SessionDep,
    text: str = Query(..., min_length=1, max_length=40),  # hiragana reading to speak
):
    # 200 audio/mpeg, or 302 to signed GCS URL when cached
```

Response header `X-Tts-Cache: hit|miss` for UI badge.

| Concern | Decision |
|---------|----------|
| Quota | **Not** Gemini tokens; ElevenLabs character credits — cache aggressively |
| Empty API key | `503` with clear code; FE shows “audio unavailable” |
| Max text length | 40 chars (one reading + small particle) |

### 6.4 Dynamic delivery speed (short readings)

A single-mora reading (`て`, `ひ`) or a short one (`ほん`) sounds unnaturally drawn-out at the
default 1.0× pace. The provider sets `voice_settings.speed` from the text length so short
readings are crisper, clamped to ElevenLabs’ 0.7–1.2 range:

| Length | speed |
|--------|-------|
| 1 char | 1.20 |
| 2 chars | 1.15 |
| 3–4 chars | 1.08 |
| 5+ chars | 1.00 |

Speed is folded into the audio cache key, so changing the curve does not return stale clips.

---

## 7. LLM explain (`POST /kanji/{char}/explain`) — LangGraph

Grounded explanation using **our** kanji row, compounds, examples, and optional RAG chunks
from the user’s visible materials (Qdrant filter per ADR-009).

### 7.1 Graph (LangGraph)

```python
# app/services/kanji_explain_graph.py
from langgraph.graph import StateGraph

class ExplainState(TypedDict):
    char: str
    ui_lang: str
    kanji_row: dict
    compounds: list[dict]
    rag_chunks: list[dict]
    draft: KanjiExplainOut | None

def build_kanji_explain_graph(llm: LLMProvider) -> CompiledGraph:
    g = StateGraph(ExplainState)
    g.add_node("load_context", load_kanji_and_vocab)      # PG repos
    g.add_node("retrieve", retrieve_material_chunks)        # vector_repo, visibility filter
    g.add_node("generate", generate_explanation)            # LLMProvider.structured
    g.add_edge("load_context", "retrieve")
    g.add_edge("retrieve", "generate")
    g.set_entry_point("load_context")
    g.set_finish_point("generate")
    return g.compile()
```

### 7.2 Structured output

```python
# app/schemas/kanji.py
class SampleWordOut(BaseModel):
    surface: str
    reading: str                               # kana
    romaji: str = ""                           # spaced, word-by-word (see §7.5)
    gloss: str
    icon: str = "📘"

class SampleSentenceOut(BaseModel):
    ja: str
    furigana: str | None = None                # full kana reading
    romaji: str = ""                           # spaced + sentence-cased (see §7.5)
    gloss: str
    icon: str = "💬"

class KanjiExplainOut(BaseModel):
    char: str
    reading_hint: str
    speak_text: str                            # ONLY this goes to ElevenLabs (e.g. ほん)
    speak_label: str | None = None             # e.g. "訓読み" — UI label only
    headline: str                              # e.g. "✋ Tangan"
    meaning_summary: str
    mnemonic: str
    reading_guide: str                         # 4–8 sentences, ui_lang — the lesson body
    sample_words: list[SampleWordOut] = Field(default_factory=list)
    sample_sentences: list[SampleSentenceOut] = Field(default_factory=list)
    explanation: str = ""                      # short recap, ui_lang — read in sheet, not TTS
    usage_notes: str | None = None             # when to use on vs kun
    examples: list[KanjiExampleOut] = Field(default_factory=list)
    grounded: bool                             # False → show warning border (like tutor)
    sources: list[SourceChipOut] = Field(default_factory=list)
    prompt_version: str
    cached: bool = False
```

### 7.5 Romaji is server-authored, spaced word-by-word

The client cannot reliably space romaji for a full sentence (wanakana transliterates a kana
run with **no word boundaries** — `からだをたいせつにしてください` → `karadaotaisetsunishitekudasai`).
So the LLM emits a correctly **segmented, sentence-cased** `romaji` for every `sample_words`
and `sample_sentences` item:

| `reading` / `furigana` | `romaji` (LLM) |
|------------------------|----------------|
| `からだをたいせつにしてください` | `Karada o taisetsu ni shite kudasai` |
| `ほん` | `hon` |

Rules baked into the prompt (§7.3): split particles (`を o`, `に ni`, `は wa`), capitalize the
first letter of a sentence, Hepburn romanization, no macrons required. The client renders
`romaji` verbatim and only falls back to its own transliterator when the field is empty.

### 7.3 Prompt (`app/prompts/kanji_explain.md`)

- **Inputs:** `{char}`, `{on_yomi}`, `{kun_yomi}`, `{meaning_id}`, `{meaning_en}`, `{mnemonic}`,
  `{compounds_json}`, `{rag_excerpt}`, `{ui_lang}`.
- **Rules:** cite material sources when `rag_excerpt` used; never invent readings; no JLPT
  labels in output; encouraging companion tone; ID/EN per `ui_lang`. Emit a spaced,
  sentence-cased `romaji` for every sample word/sentence (§7.5) — split particles, capitalize
  sentence starts; the client renders it verbatim.
- **Task tier:** `Task.MNEMONIC` / Flash ([`23`](23-gemini-model-router-and-prompts.md)).

### 7.4 Caching & quota

```python
async def explain(self, uid, char: str, *, ui_lang: str) -> KanjiExplainOut:
    cached = await self.repo.explain_cache_get(char, ui_lang)
    if cached:
        return cached.model_copy(update={"cached": True})
    await self.quota.assert_tokens(uid, estimate=800)   # pre-check
    out = await self.graph.ainvoke({"char": char, "ui_lang": ui_lang, "user_id": uid})
    await self.repo.explain_cache_put(char, ui_lang, out)
    await self.usage.write_tokens(uid, ...)
    return out
```

Cache table (one migration file): `kanji_explanations (char, ui_lang, payload jsonb, prompt_version, created_at)`.

---

## 8. Stroke-order data

| Layer | Responsibility |
|-------|----------------|
| **Postgres** | `kanji.strokes` count (from KANJIDIC2 / card extraction) |
| **Client** | Hanzi Writer loads KanjiVG-derived stroke data by glyph |
| **Server** | none (no SVG hosting in MVP) |

If offline stroke quiz is required later, bundle a subset of Hanzi Writer char data in the
PWA precache — not a backend concern.

---

## 9. Handlers summary

```python
# app/routers/srs.py — additions
@router.post("/srs/check", response_model=CheckOut)
async def check(body: CheckIn, user: CurrentUserDep, session: SessionDep): ...

# app/routers/kanji.py — additions
@router.get("/kanji/suggest", response_model=KanjiSuggestOut)
@router.get("/kanji/{char}/audio")
@router.post("/kanji/{char}/explain", response_model=KanjiExplainOut)
```

Thin handlers → `KanjiReviewService` (or extend `SrsService` + `ReaderService` until the
slice grows). Commit once per request.

---

## 10. Acceptance criteria (trace F3/F4, stories 2-1..2-4, new 2-5)

| AC | Test |
|----|------|
| `/srs/check` accepts normalized kana and returns expected readings | `test_check_production_correct` |
| Long-vowel variants match | `test_check_long_vowel_alias` |
| `/kanji/{char}/audio` returns cached MPEG | `test_kanji_audio_cache` |
| `/kanji/{char}/explain` grounded when RAG hits; `grounded=false` otherwise | `test_kanji_explain_grounded` |
| Explain respects quota | `test_kanji_explain_quota` |
| `/kanji/suggest` prefix search scoped to deck | `test_kanji_suggest_deck` |
| Review log stores `production_correct` | `test_review_logs_production_meta` |

---

## 11. Implementation order (suggested)

1. **FE Study sheet (mock)** — bottom sheet UX + local recall history (this sprint)
2. **`kanji_recall_events` + `/srs/check` + `/srs/recall/skip`** — history + recall flow
3. **`/kanji/{char}/explain`** — LangGraph + `speak_text`
4. **`/kanji/{char}/speak`** — ElevenLabs Frieren + GCS + idb cache
5. **`/kanji/suggest`** — autocomplete
6. **Hanzi Writer** in study sheet Write tab
7. **Voice recall** — short STT → `/srs/check`

---

## 12. Open questions / to verify

- ElevenLabs credit budget per user per day (soft cap?).
- Whether `/srs/check` should rate-limit per user to prevent enumeration.
- Explain cache invalidation when kanji row or linked vocab changes.
- Trigram index for reading prefix search at 200+ vs 2000+ kanji scale.

> Next: contract details in [`10-api-contract.md`](10-api-contract.md) §7.1 · FE
> [`27-feature-kanji-rich-review.md`](../../frontend/docs/27-feature-kanji-rich-review.md).
