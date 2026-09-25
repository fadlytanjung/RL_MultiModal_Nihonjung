# 04 — API Contract (shared source of truth)

> The single contract both `backend/` and `frontend/` implement against. Neither side
> invents fields. JSON is **`snake_case`** (ADR-006). All times are RFC-3339 UTC. IDs are
> UUIDv7 strings. Base path: `/api/v1`. Auth: `Authorization: Bearer <access_jwt>` unless
> marked _public_.

---

## 1. Conventions

- **Versioning:** path-prefixed `/api/v1`. Breaking changes → `/v2`.
- **Content type:** `application/json; charset=utf-8`; uploads use `multipart/form-data`.
- **Pagination:** cursor-based — `?limit=&cursor=`; response `{ items, next_cursor }`.
- **Idempotency:** mutating POSTs accept `Idempotency-Key` header (used by offline sync).
- **Errors:** uniform envelope (see §3).
- **Rate/limit headers:** metered routes return `X-RateLimit-Remaining-Tokens` and, for
  voice, `X-RateLimit-Remaining-Audio-Seconds`.
- **Tracing:** every response echoes `X-Request-Id`.

---

## 2. Endpoint map

```mermaid
flowchart TB
    subgraph Auth
        a1[GET /auth/login]
        a2[GET /auth/callback]
        a3[POST /auth/refresh]
        a4[POST /auth/logout]
        a5[GET /me]
    end
    subgraph Tutor & Grammar
        t1[POST /tutor/ask]
        t2[GET /grammar/points]
        t3[POST /grammar/drills:generate]
        t4[POST /grammar/drills/:id/grade]
    end
    subgraph Speaking
        s1[GET /speaking/scenarios]
        s2[WS /speaking/session]
        s3[GET /speaking/sessions/:id]
        s4[POST /speaking/sessions/:id/cards]
    end
    subgraph AI Tutor realtime
        ai1[GET /tutor/scenarios]
        ai2[WS /tutor/session]
        ai3[GET /tutor/sessions/:id]
    end
    subgraph Translator
        x1[WS /translator/session]
        x2[GET /translator/sessions/:id]
    end
    subgraph Speech-to-Text
        st1[POST /stt/transcribe]
        st2[WS /stt/stream]
    end
    subgraph SRS & Reading
        r1[GET /srs/due]
        r2[POST /srs/review]
        r3[POST /srs/sync]
        r4[GET /kanji/:char]
        r5[GET /reader/passages/:id]
        r6[GET /reader/define]
    end
    subgraph Library & Admin
        l1[POST /library/uploads]
        l2[GET /library/sources]
        l3[GET /admin/usage]
        l4[PATCH /admin/users/:id/quota]
        l5[GET /dashboard]
    end
```

---

## 3. Error envelope (uniform)

```jsonc
// HTTP 4xx/5xx
{
  "error": {
    "code": "quota_exceeded",          // stable machine string (see catalog)
    "message": "Daily speaking limit reached.",
    "details": { "remaining_audio_seconds": 0 }, // optional, code-specific
    "request_id": "req_01J..."
  }
}
```

**Error code catalog (stable strings):**

| HTTP | `code` | When |
|------|--------|------|
| 400 | `validation_error` | body/query failed schema; `details.fields[]` |
| 401 | `unauthenticated` | missing/expired/invalid JWT |
| 403 | `not_allowlisted` | email not on allowlist |
| 403 | `forbidden_role` | role lacks permission (e.g. learner hitting admin) |
| 404 | `not_found` | resource/id absent or not visible to caller |
| 409 | `conflict` | idempotency/version conflict (sync) |
| 422 | `unprocessable` | semantically invalid (e.g. ungradeable drill) |
| 429 | `quota_exceeded` | token/audio cap hit; `details.remaining_*` |
| 502 | `upstream_unavailable` | Gemini/Qdrant/LlamaParse failed after retries |
| 503 | `service_unavailable` | DB/pool/Qdrant down |

---

## 4. Auth endpoints

### `GET /auth/login` _(public)_
Redirects to Google OAuth consent. Query: `?redirect=<app_path>` (post-login target).

### `GET /auth/callback` _(public)_
OAuth redirect target. On success: upsert user (if allowlisted), issue tokens, redirect to
the PWA with a short-lived code or set cookies (see [`05`](12-security-and-quota.md) for the
exact token-delivery decision). Non-allowlisted → redirect to `/request-access`.

### `POST /auth/refresh`
```jsonc
// req
{ "refresh_token": "..." }
// 200
{ "access_token": "...", "expires_in": 3600 }
```

### `POST /auth/logout`
Revokes the refresh token. `204`.

### `GET /me`
```jsonc
// 200
{
  "id": "usr_01J...",
  "email": "you@example.com",
  "display_name": "You",
  "role": "admin",                 // "admin" | "learner"
  "ui_lang": "id",                 // "id" | "en"
  "timezone": "Asia/Singapore",    // IANA; browser posts via PATCH /me
  "photo_url": null,               // freshly GCS-signed each call (or null)
  "onboarding": { "profile": true }, // first-run UI state; truthy key = dismissed/done → hide it
  "preferences": { "kanji_smart_order": true }, // cross-device prefs (PATCH /me/preferences)
  "quota": {
    "enabled": true,               // false = admin bypass (limits not enforced)
    "daily_audio_limit_seconds": 1800,
    "daily_token_limit": 2000000,
    "audio_seconds_used_today": 320,
    "tokens_used_today": 41200,
    "monthly_audio_limit_seconds": 54000,
    "audio_seconds_used_month": 5400,
    "remaining_tokens": 1958800,
    "remaining_audio_seconds": 1480,
    "breakdown": []                // admin-only per-operation day totals — see below
  }
}
```
When `role === "admin"`, `quota.breakdown` lists today's metered operations:
`[{ "operation": "content_generation", "tokens": 12000, "audio_seconds": 0 }, …]`.
Learners receive `breakdown: []` (aggregate meters only).

### `PATCH /me`
```jsonc
// req (any subset)
{ "display_name": "…", "ui_lang": "en", "timezone": "Asia/Jakarta" }
// 200 → MeResponse
```

### `PATCH /me/preferences`
Shallow-merges `prefs` into the user's `preferences` map (cross-device). Returns full `/me`.
```jsonc
// req — persist Kanji "Smart order" toggle
{ "prefs": { "kanji_smart_order": true } }
// 200 → MeResponse
```

### `PATCH /me/onboarding`
Marks first-run UI step(s) as seen/done so they never reappear on any device (replaces per-device
`localStorage`). Shallow-merges `steps` into the user's `onboarding` map; open-ended so the same
endpoint serves the intro banners today and a future step-based tour. Returns the full `/me`.
```jsonc
// req — dismiss the Kanji page intro banner
{ "steps": { "kanji": true } }
// 200 → MeResponse with the merged "onboarding" map
```

---

## 5. Tutor & Grammar

### `POST /tutor/ask` — F7, metered(tokens)
```jsonc
// req
{
  "question": "Beda ばかり / ところ / はず?",
  "ui_lang": "id",                 // answer language; defaults to user's
  "lesson": 46,                    // optional filter
  "grammar_point_id": null         // optional filter
}
// 200
{
  "answer": "…penjelasan dalam Bahasa Indonesia…",
  "citations": [
    { "source_id": "src_…", "file_name": "Minna_Bab46.pdf", "page": 305, "lesson": 46 }
  ],
  "examples": [
    { "ja": "彼は学生のはずだ。", "furigana": "かれ|は|がくせい|の|はず|だ", "gloss": "Dia pasti mahasiswa." }
  ],
  "grounded": true                 // false → returned the honest fallback
}
```
If out-of-corpus: `grounded=false`, `answer` is the "not in your materials" message,
`citations=[]`.

### `GET /grammar/points?lesson=&q=&limit=&cursor=`
```jsonc
{ "items": [ { "id": "gp_…", "name": "〜はず", "lesson": 46, "jlpt": "N4",
              "explanation_id": "…", "explanation_en": "…" } ], "next_cursor": null }
```

### `POST /grammar/drills:generate` — F6, metered(tokens)
```jsonc
// req
{ "grammar_point_id": "gp_…", "style": "ujian", "count": 8,
  "types": ["fill_particle","transform","mcq"] }
// 200
{ "drill_set_id": "ds_…",
  "items": [
    { "id":"di_…","type":"mcq","prompt":"怖いです→？","choices":["怖そう","怖よう"],"lesson":46 }
  ] }
```

### `POST /grammar/drills/:id/grade` — F6, metered(tokens)
```jsonc
// req  (di_… = drill item id)
{ "item_id":"di_…", "answer":"怖そう" }
// 200
{ "correct": true, "corrected_form": "怖そう",
  "explanation": "…why…", "can_mint_card": false }
```

---

## 6. Speaking (voice)

### `GET /speaking/scenarios`
```jsonc
{ "items": [ { "id":"jibun_shoukai","title_id":"Perkenalan diri","title_en":"Self-introduction",
              "lesson": null, "level":"N4" } ] }
```

### `WS /speaking/session` — F1/F2, metered(audio)
WebSocket. Full frame protocol in [`48-realtime-tutor-websocket.md`](48-realtime-tutor-websocket.md).
Summary:
- **Open:** client sends `{ "type":"start", "scenario_id":"jibun_shoukai", "lesson":46 }`.
  Server pre-checks audio quota; on fail closes with `{ "type":"error","code":"quota_exceeded" }`.
- **Stream up:** binary PCM/Opus audio frames (client mic).
- **Stream down:** binary audio (tutor) + `{ "type":"transcript","role":"tutor|user","text","furigana" }`.
- **Meter:** server periodically emits `{ "type":"quota","remaining_audio_seconds":N }`; at 0
  sends `{ "type":"session_end","reason":"quota" }` then closes.
- **End:** client `{ "type":"end" }` → server returns `{ "type":"feedback", session_id, ... }`.

### `GET /speaking/sessions/:id`
```jsonc
{ "id":"ses_…","scenario_id":"jibun_shoukai","lesson":46,"audio_seconds":142,
  "started_at":"…","transcript":[ {"role":"user","text":"…","furigana":"…"} ],
  "feedback": { "errors":[…], "suggestions":[…], "underused_words":[…] } }
```

### `POST /speaking/sessions/:id/cards` — F2
Mint SRS cards from session errors.
```jsonc
// req
{ "error_ids": ["err_1","err_3"] }   // empty → mint all
// 200
{ "created_card_ids": ["crd_…","crd_…"], "due_now": 2 }
```

---

## 6.5 Translator (live interpreter) — F14

Two-way real-time interpreter for talking with staff / 日本人. **Ungrounded** (no corpus
filter — faithful interpretation, not teaching; ADR-011). Reuses the voice proxy + audio
quota. Full frame protocol in
[`backend/13-translator-websocket.md`](17-translator-websocket.md).

### `WS /translator/session` — F14, metered(audio)
WebSocket. Summary:
- **Open:** client sends
  `{ "type":"start", "direction":"id_en_to_ja"|"ja_to_id_en", "source_lang":"id"|"en"|"ja", "ui_lang":"id"|"en", "save_transcript":false, "speak_target":true }`.
  Server pre-checks audio quota; on fail closes with `{ "type":"error","code":"quota_exceeded" }`.
- **Stream up:** binary PCM/Opus audio frames (speaker's mic, in `source_lang`).
- **Stream down:** per utterance →
  `{ "type":"interpretation", "source_text":"…", "source_lang":"ja", "translated_text":"…", "target_lang":"id", "is_final":true }`,
  plus optional binary TTS audio of `translated_text` when `speak_target=true`.
- **Swap direction mid-session:** client `{ "type":"set_direction", "direction":"ja_to_id_en" }`.
- **Meter:** server periodically emits `{ "type":"quota","remaining_audio_seconds":N }`; at 0
  sends `{ "type":"session_end","reason":"quota" }` then closes.
- **End:** client `{ "type":"end" }`. If `save_transcript=true`, server persists a
  `session_mode='translator'` session and returns `{ "type":"session_saved","session_id":"ses_…" }`;
  otherwise the session is ephemeral (nothing stored).

### `GET /translator/sessions/:id` — only if saved
```jsonc
{ "id":"ses_…","mode":"translator","audio_seconds":210,"started_at":"…",
  "turns":[ { "source_lang":"ja","source_text":"いらっしゃいませ","target_lang":"id","translated_text":"Selamat datang" } ] }
```

---

## 6.6 Speech-to-Text (standalone) — metered(audio)

**Transcription only — feature-agnostic.** It turns audio into text and nothing else; the caller
decides what to do with the transcript (kanji recall POSTs it to `/srs/check`; the translator /
AI-speaking reuse the same stream). Keys never reach the browser (ADR-004): the client streams
PCM to us, we relay to ElevenLabs Scribe. Full provider notes in
[`48-realtime-tutor-websocket.md`](48-realtime-tutor-websocket.md) (sibling of the tutor WS).

### `POST /stt/transcribe` — one-shot
`multipart/form-data`: `audio` (clip, webm/mp4/wav) + optional `language` (`ja`|`en`|`id`, default `ja`).
```jsonc
// 200
{ "text":"くち", "language":"ja", "model":"scribe_v2" }
```

### `WS /stt/stream` — realtime VAD
Browser ⇄ api WebSocket. Server-side VAD auto-commits a `final` when the speaker pauses, so the
mic "stops itself"; the client may also send `stop` to flush early. Hard-capped at
`stt_max_stream_secs` (30s). Auth rides in the `start` frame (not the URL), mirroring the
speaking WS.

```jsonc
// client → server
{ "type":"start", "access_token":"…", "language":"ja", "max_duration_secs":30 }
{ "type":"audio", "audio_base64":"<PCM16 mono 16kHz>", "duration_ms":256 }
{ "type":"stop" }                       // manual flush + commit

// server → client
{ "type":"ready" }
{ "type":"partial", "text":"く" }       // interim, may change
{ "type":"final",   "text":"くち" }     // committed segment (VAD or manual) — terminal
{ "type":"error",   "code":"quota_exceeded", "message":"…" }
```

> The kanji loop does **not** call STT and check in one request — STT returns the transcript,
> then the client POSTs it to [`/srs/check`](#post-srscheck--production-recall-no-fsrs-write)
> with `mode=spoken`. (There is no `/srs/transcribe`; transcription is not an SRS concern.)

---

## 6.7 AI Tutor (realtime conversation) — F1

The grounded, interruptible **AI Tutor**: continuous **ElevenLabs STT → our LangGraph agent →
ElevenLabs TTS** (no Gemini Live, no hosted agent). **Supersedes** the `/speaking` Gemini-Live
engine (§6) as the F1 implementation. Full frame protocol + barge-in in
[`backend/48`](48-realtime-tutor-websocket.md); agent in [`backend/47`](47-realtime-tutor-agent.md).

### `GET /tutor/scenarios`
```jsonc
{ "items": [ { "id":"jibun_shoukai","title_id":"Perkenalan diri","title_en":"Self-introduction","lesson":null },
             { "id":"combini","title_id":"Di konbini","title_en":"At the convenience store","lesson":46 } ] }
```

### `WS /tutor/session` — F1, metered(audio + tokens)
WebSocket. Summary (frames in [`backend/48`](48-realtime-tutor-websocket.md) §9):
- **Open:** client sends
  `{ "type":"start", "scenario_id":"combini", "lesson":46, "ui_lang":"en", "mode":"open_mic", "self_report":null, "save_transcript":false, "session_id":null }`.
  **`scenario_id` is optional** — `null` or `"free_talk"` opens a free conversation (materials are
  not required; doc 47 §5.1); `lesson` may be `null`. `self_report` (`"beginner"|"developing"|"confident"`)
  is the optional onboarding placement (doc 47 §4.1). Server pre-checks audio **and** tokens; on
  fail closes with `{ "type":"error","code":"quota_exceeded" }`. On open the server sends
  `{ "type":"session_started", session_id, level, session_secs }` — `session_secs` is the **3-min
  countdown cap** (default 180; doc 48 §5.2) the FE counts down from. STT runs **language
  auto-detect** so an English code-switch transcribes cleanly (doc 48 §5.1).
- **Stream up (tap-to-talk):** base64 `{ "type":"audio","audio_base64","duration_ms" }` frames **only
  while the learner is recording**; `{ "type":"commit" }` (tap-again-to-stop), `{ "type":"hint" }`
  ("don't know what to say?"), optional `{ "type":"barge_in" }`, `pause`, `resume`, `end`. The mic is
  closed otherwise so the tutor never records its own voice (doc 48 §2/§5).
- **Stream down:** `{ "type":"stt_partial","text" }`, `{ "type":"learner_final","turn_id","text","furigana" }`,
  `{ "type":"learner_meta","turn_id","romaji","en" }` (server-authored romaji + English of the
  learner line — the "Did you mean" helper), streaming `{ "type":"tutor_caption","turn_id","delta","is_final" }`
  (the final carries `reply_romaji` + `reply_en`), binary MP3 TTS bracketed by
  `{ "type":"audio_start","turn_id" }`/`{ "type":"audio_end","turn_id" }`,
  `{ "type":"scaffold","want","say_ja","romaji" }`, `{ "type":"correction","original","fixed","note","tag" }`.
  The learner and tutor turns carry **distinct** `turn_id`s.
- **Interrupt (opt-in):** an explicit client `{ "type":"barge_in" }` cancels the in-flight turn;
  the server replies `{ "type":"barge_in","at":<ms> }` and the client flushes playback. Not
  auto-triggered (turn-taking, doc 48 §5).
- **Adapt:** on a committed pace change, `{ "type":"pace","direction":"slower"|"faster" }` — a felt
  cue only, **never** a level/band name (doc 47 §4; FE renders a toast).
- **Meter:** `{ "type":"quota","remaining_audio_seconds":N }` per turn. If a daily cap (audio **or**
  tokens) is hit MID-session → `{ "type":"quota_exceeded","kind":"audio"|"tokens" }`: the server stops
  accepting metered input and the FE shows a one-button **"End session"** modal (no auto-kill); the
  learner ends → recap + `session_end:"quota"` (doc 48 §7). The tutor **never auto-prompts** a quiet
  learner (reply-only, doc 47 §5); the 3-min countdown bounds an idle socket → `reason:"time"`.
- **End:** client `{ "type":"end" }` (or countdown/quota) → the recap **evaluation**
  `{ "type":"recap", session_id, wins, improve, tip, corrections, minutes, duration_secs, level_end }`
  then `{ "type":"session_end","reason":"user"|"time"|"quota" }`. Ephemeral unless `save_transcript=true`.

### `GET /tutor/sessions/:id` — saved conversation (≥30s sessions; `id` = the `session_id` the WS sent)
```jsonc
{ "session_id":"…", "scenario_id":"combini", "duration_secs":248, "started_at":"…",
  "turns":[ {"turn_id":"…","role":"learner","text":"…","ts":"…"}, {"turn_id":"…","role":"tutor","text":"…","ts":"…"} ] }
```

---

## 7. SRS & Reading

### `GET /srs/due?deck=&limit=` — F3
```jsonc
{ "items": [
  { "id":"crd_…","card_type":"kanji","ref_id":"教","due":"…",
    "front": {…}, "back": {…}, "fsrs_state": {"stability":4.2,"difficulty":5.1} }
] }
```

### `POST /srs/review` — F3/F5 (online single review)
```jsonc
// req
{ "card_id":"crd_…","rating":3,"reviewed_at":"…","mode":"recognition|spoken",
  "spoken_reading":"きょう" }   // mode=spoken only; server checks correctness
// 200
{ "card_id":"crd_…","next_due":"…","fsrs_state":{…},"spoken_correct":true }
```

### `POST /srs/sync` — X-2 offline reconcile
Batched, idempotent. See [`backend/09`](24-srs-fsrs-service.md) and [`frontend/04`](../../frontend/docs/10-offline-sync-indexeddb.md).
```jsonc
// req
{ "reviews": [
   { "client_id":"uuid","card_id":"crd_…","rating":2,"reviewed_at":"…","mode":"recognition" }
  ] }
// 200
{ "applied": [ { "client_id":"uuid","card_id":"crd_…","next_due":"…","fsrs_state":{…} } ],
  "conflicts": [] }
```

### `GET /kanji/:char` — F3/F4
```jsonc
{ "char":"論","on_yomi":["ロン"],"kun_yomi":[],"primary_reading":"ろん",
  "meaning_id":"teori","meaning_en":"theory",
  "strokes":15,"jlpt":"N4","pitch":"…","mnemonic":"…",
  "examples":[ {"ja":"論文","furigana":"ろんぶん","gloss_id":"…"} ] }
```

#### Kanji back payload (in `/srs/due` items)
```jsonc
"back": {
  "char":"論",
  "on_yomi":["ロン"],
  "kun_yomi":[],
  "primary_reading":"ろん",
  "meaning_id":"teori",
  "meaning_en":"theory",
  "mnemonic":"…",
  "strokes":15,
  "examples":[{"ja":"論文","furigana":"ろんぶん","gloss_id":"…"}]
}
```

### §7.1 Kanji rich review — F3/F4 (phase 2)

> Normative detail: [`31-kanji-rich-review.md`](31-kanji-rich-review.md) · FE
> [`../../frontend/docs/27-feature-kanji-rich-review.md`](../../frontend/docs/27-feature-kanji-rich-review.md).

### `POST /srs/bootstrap?limit=` — deck seed
Mint kanji cards from the shared library for the caller (idempotent per glyph).
```jsonc
// 200
{ "created": 50, "deck_size": 50 }
```

### `POST /srs/check` — production recall (no FSRS write)
Writes `kanji_recall_events` with `outcome` correct|wrong.
```jsonc
// req
{ "card_id":"crd_…","answer":"ろん","mode":"production|spoken" }
// 200
{ "correct":true,"normalized_answer":"ろん","expected":["ろん"],"primary_reading":"ろん" }
```

### `POST /srs/recall/skip` — could not guess (show answer)
Writes `kanji_recall_events` with `outcome` skipped.
```jsonc
// req
{ "card_id":"crd_…","reviewed_at":"…" }
// 204
```

### `GET /srs/due/personalized?limit=&session_goal=&smart=` — adaptive order
Same `DueResponse` as `/srs/due`, but ordered by the caller's recall history
(`kanji_recall_events`: recent wrong/skipped float up) + vocab overlap. `smart=llm` requests
LLM refinement (v2), else deterministic recall-weighted (v1). Header
`X-Due-Strategy: fsrs|personalized_v1|personalized_v2`. Falls back to FSRS order on any error
(still 200). Normative: [`32-kanji-due-personalization.md`](32-kanji-due-personalization.md).
```jsonc
// 200 — identical shape to /srs/due
{ "items":[ … ], "total_due":24, "deck_size":50 }
```

### `POST /srs/review` — extended fields
```jsonc
// req (additive)
{ "card_id":"crd_…","rating":3,"reviewed_at":"…","mode":"production",
  "production_answer":"ろん","production_correct":true,"elapsed_ms":4200 }
```

### `GET /kanji/suggest?q=&scope=deck|library&limit=` — reading autocomplete
```jsonc
{ "items":[ {"char":"本","reading":"ほん","match":"prefix","in_deck":true} ] }
```

### `GET /kanji/:char/strokes` — stroke-order data for the PWA writer
Served from our owned catalog (`kanji_strokes`), not the public CDN. On a miss the api fetches the
hanzi-writer CDN once, stores it (`source: "hanzi-writer"`), and serves it thereafter; glyphs the
CDN lacks (kokuji) are pre-seeded from KanjiVG (`source: "kanjivg"`). `404 not_found` when no
source has the glyph (client falls back to the static glyph). Shape is hanzi-writer's
(`strokes` = filled outline paths, `medians` = centerline points) in its ~1024 y-up box.
```jsonc
// 200
{ "char":"南","strokes":["M 505 630 …Z"],"medians":[[[315,643],[695,682]]],
  "rad_strokes":null,"source":"hanzi-writer" }
```
> Normative: [`45-kanji-stroke-catalog.md`](45-kanji-stroke-catalog.md).

### `GET /kanji/:char/speak?text=` — pronunciation (ElevenLabs, Frieren voice)
Speaks **only** `text` (short kana, e.g. `ほん`) — not the full explain paragraph.
Returns `audio/mpeg`; header `X-Tts-Cache: hit|miss`. Server GCS + client idb cache.

### `POST /kanji/:char/explain` — grounded LLM explanation
```jsonc
// req
{ "ui_lang":"id|en" }
// 200
{ "char":"論","reading_hint":"ろん","speak_text":"ろん","speak_label":"訓読み",
  "headline":"📖 Theory","meaning_summary":"…","mnemonic":"…","reading_guide":"…",
  "sample_words":[ {"surface":"論文","reading":"ろんぶん","romaji":"ronbun","gloss":"thesis","icon":"📘"} ],
  "sample_sentences":[ {"ja":"体を大切にしてください","furigana":"からだをたいせつにしてください",
    "romaji":"Karada o taisetsu ni shite kudasai","gloss":"Please take care of your body","icon":"💬"} ],
  "explanation":"…","usage_notes":"…",
  "examples":[…],"grounded":true,"sources":[{"file_name":"…","lesson":47}],
  "prompt_version":"a1b2c3","cached":false }
```
Token-metered; cached by `(char, ui_lang)`. Use `speak_text` for `/speak`. `romaji` on each
sample is **server-authored, spaced word-by-word** (client renders verbatim,
[`31` §7.5](31-kanji-rich-review.md)).

### `GET /reader/passages/:id?furigana=smart` — F8
`furigana` ∈ `off|all|smart`. `smart` uses caller's retention to decide ruby.
```jsonc
{ "id":"psg_…","lesson":46,"title":"…",
  "tokens":[ {"surface":"論文","reading":"ろんぶん","show_ruby":true,"vocab_id":"voc_…"} ] }
```

### `GET /reader/define?surface=論文&lesson=46` — F8
```jsonc
{ "surface":"論文","reading":"ろんぶん","gloss_id":"…","gloss_en":"…","mnemonic":"…",
  "source":{ "file_name":"…","page":305,"lesson":46 },"addable":true }
```

---

## 8. Library & Admin

### `POST /library/uploads` — F11 (admin) multipart
Returns the registered source + kicks the ingest job.
```jsonc
// 202
{ "source_id":"src_…","file_name":"Minna_Bab46.pdf","status":"pending" }
```

### `GET /library/sources`
```jsonc
{ "items":[ {"id":"src_…","file_name":"…","lesson":46,"visibility":"shared",
            "status":"ready","pages":40,"ingested_at":"…"} ], "next_cursor":null }
```

### `GET /admin/usage?from=&to=` — F13 (admin)
```jsonc
{ "ceiling_usd": 200,
  "users":[ {"user_id":"usr_…","email":"…","audio_seconds":5400,
             "tokens_in":1.2e6,"tokens_out":3.4e5,"est_cost_usd":7.8} ],
  "totals":{ "est_cost_usd": 71.2 } }
```

### `PATCH /admin/users/:id/quota` — F13 (admin)
```jsonc
// req (any subset)
{ "daily_audio_limit_seconds":600,"daily_token_limit":200000,"enabled":true }
// 200 → updated quota object
```

### `GET /dashboard` — F13 (learner)
```jsonc
{ "due_today":24,"reviewed_today":40,"retention_pct":0.91,
  "kanji_known":182,"kanji_total":300,"grammar_mastered":18,
  "voice_minutes_week":36,"error_themes":[ {"theme":"て-form","count":7} ] }
```

---

## 8b. Lessons (exercise bank) — F15

> Full specs: model [`38`](38-learning-content-model.md) · generation [`39`](39-content-generation-pipeline.md)
> · merge-back [`40`](40-content-merge-back-and-chapter-read.md) · review [`41`](41-content-review-and-improvement.md)
> · delivery [`42`](42-lessons-delivery-api.md). The bank is **shared + pre-generated**; the learner
> path is **chapters only** (no level/JLPT field). `ExerciseOut` **never** includes `grading`,
> `evidence_chunk_ids`, or internal `source_id` provenance.

**Learner**
```jsonc
// GET /lessons/path?lang=id
{ "chapters": [ { "chapter_id":"uuid","chapter_no":2,"title_id":"Bab 2 — Ini apa?",
                  "title_en":"Lesson 2 — What is this?","order_index":2,"total":22,"completed":7,
                  "parts_total":3,"completed_parts":1,"state":"active","xp":40 } ] }

// GET /lessons/chapters/{chapter_id}?lang=id&part=0
//   part = 0-based part index within the chapter (not page size)
{ "session": { "id":"uuid","chapter_id":"uuid","part_index":0,"parts_total":3,"completed":0,"total":10 },
  "exercises": [ /* ExerciseOut: { id, type, skill, content (NO answers), audio_asset_ids } */ ] }

// POST /lessons/exercises/{id}/answer
// req  { "session_id":"uuid","answer":<type-specific>,"lang":"id","elapsed_ms":4200,"spoken_text":null }
// 200  { "correct":true,"expected":<revealed>,"explanation_id":"…","explanation_en":"…",
//        "explanation_romaji":"…","meaning_id":"…","meaning_en":"…","ja":"…","romaji":"…",
//        "source":{ "source_id":"uuid","file_name":"…","page":17 } }

// POST /lessons/exercises/{id}/explain  → { "body":"…","body_romaji":"…","cached":true }
//   LLM on cache miss only — **quota metering not wired yet** (doc 42)
// POST /lessons/exercises/{id}/feedback   { "vote":"down","reason":"wrong_answer","comment":"" }  → 202
//   ↑ a 'down' report is QUEUED status=pending; it does NOT change content until an admin validates it.
//     'up' is informational. Response: { "status":"pending" }.
// GET  /lessons/audio/{asset_id}          → audio/mpeg (or 302 signed GCS), X-Tts-Cache: hit|miss
// GET  /lessons/tts?text=…                 → audio/mpeg, on-demand Frieren-voice TTS (cached by hash), X-Cache-Hit

// GET /sources/{source_id}/markdown?lang=id&page_from=&page_to=   → reader/merge-back (doc 40)
// GET /chapters/{lesson}/markdown?lang=id                         → stitched chapter doc (Bab integer, not chapter UUID)
```

**Admin — content studio** (role=admin; generation/improve are token-metered)
```jsonc
// Chapters
// POST /admin/chapters                                  { level, chapter_no, title_id, source_id }
// GET  /admin/chapters                                  → list
// GET  /admin/chapters/{id}                             → detail
// POST /admin/chapters/{id}/autofill-title-en           → LLM title_en from title_id
// POST /admin/chapters/{id}/publish | /unpublish        → requires ≥1 active exercise
// POST /admin/chapters/{id}/generate
//   { counts_by_type:{mcq:8,match_pairs:4,...}, langs:["id"], audio:false, level:"N5", mode:"topup" }
//   → 200 GenerationRunOut (sync inline run today; not 202 poll-only)
// POST /admin/chapters/{id}/backfill-evidence           → { scanned, updated, skipped, failed }
// GET  /admin/chapters/{id}/exercises?status=&type=&limit=&offset=   → offset pagination + total
// GET  /admin/chapters/{id}/material                    → merged markdown preview
// GET  /admin/chapters/{id}/runs                        → generation run history
// GET  /admin/generation-runs/{run_id}                  → { status, totals:{created,skipped,...} }

// Feedback + improve (doc 41)
// GET  /admin/feedback?status=pending&chapter_id=&reason=   → learner-report validation queue
// POST /admin/feedback/{id}/validate   { valid:true|false, note }   → validated (flags item) | rejected
// POST /admin/feedback/{id}/resolve                          → close when fix already shipped
// POST /admin/exercises/{id}/improve    { instruction, regenerate:["content","grading","explanation"] }
//   → RevisionOut status=proposed (only when exercise.status=flagged)
// GET  /admin/exercises/{id}/revisions                     → list proposed/applied/rejected
// POST /admin/exercises/revisions/{id}/approve | /reject    → apply or discard proposal
// GET  /admin/exercises/{id}/evidence                      → Qdrant chunk snippets for review

// Sources + uploads
// POST /admin/uploads  (multipart)                         → staged original
// GET  /admin/uploads                                      → list staged
// POST /admin/uploads/{id}/process                         → slice → ingest
// GET  /admin/sources · GET /admin/sources/{id}
// POST /admin/sources/{id}/reingest · GET .../signed-url
// POST /admin/sources/{source_id}/payload                  → backfill lesson/jlpt on Qdrant + PG

// NOT IMPLEMENTED (deferred — do not call from FE):
// GET  /admin/exercises?status=flagged  (global list — use feedback queue or chapter exercises filter)
// PATCH /admin/exercises/{id}           (manual edit — use improve → approve)
// POST /admin/exercises/{id}/archive · POST .../revert · POST /admin/audio-assets/{id}/resynth
```

**Admin — uploads/slicing, users, allowlist** (role=admin; full list in [`15`](15-rest-library-admin-dashboard.md) §2b, [`18`](18-ingestion-overview-and-job.md) §7)
```jsonc
// POST /admin/uploads  (multipart, once)                → { upload_id, file_name, page_count }
// POST /admin/uploads/{id}/process
//   { slices:[ { page_from, page_to, chapter_no, title_id, level, lang, visibility } ] }  // → one source/chapter per slice
//   | { reference:true }                                                                   // → ingest whole file, no chapter, no generation
// GET  /admin/users  ·  PATCH /admin/users/{id}  (role: "admin"|"learner", display_name, ui_lang)
// POST /admin/users/{id}/deactivate | /reactivate   ·  DELETE /admin/users/{id}            // deactivate = is_active=false (preferred)
// GET/POST/DELETE /admin/allowlist                                                          // {email, role}
// GET /admin/sources · DELETE /admin/sources/{id} · POST /admin/sources/{id}/reingest
// (deferred) /admin/plans, /admin/users/{id}/subscription — subscription packaging, doc 44
```

| Route | Metered |
|-------|---------|
| `GET /lessons/*` (path, chapter), `*/answer`, `*/feedback`, `*/markdown` | no (DB/STT only) |
| `POST /lessons/exercises/:id/explain` | tokens **on cache miss only** (metering TBD) |
| `GET /lessons/tts` | audio (Frieren TTS; cache hit → free) |
| `POST /admin/chapters/:id/generate` | tokens (`operation=content_generation`) |
| `POST /admin/exercises/:id/improve` | tokens (`operation=exercise_improve`) |
| Ingest job completion | tokens (`operation=material_ingest`) |

---

## 9. Shared type seeds (TypeScript)

> Canonical types live in `frontend/src/shared/api/types.ts`, generated/derived from this
> contract. Seeds (the client maps `snake_case`→`camelCase` at the edge, ADR-006):

```ts
export type Role = "admin" | "learner";   // 'learner' renamed from 'tester' (FE 34 §7, doc 12 §4b.4)
export type UiLang = "id" | "en";
export type CardType = "kanji" | "vocab" | "grammar" | "production";
export type FuriganaMode = "off" | "all" | "smart";
export type Rating = 1 | 2 | 3 | 4;            // FSRS: again|hard|good|easy

export interface Citation { source_id: string; file_name: string; page: number; lesson: number | null; }
export interface ApiError { error: { code: string; message: string; details?: unknown; request_id: string } }
```

---

## 10. Coverage matrix (endpoint → feature/story)

| Endpoint | Feature | Story |
|----------|---------|-------|
| `/auth/*`, `/me` | F9 | 0-1 |
| quota headers + 429 | F10 | 0-2 |
| `/library/*` | F11 | 0-3 |
| `WS /speaking/session` | F1, F5 | 1-1, 2-3 |
| `/speaking/sessions/:id/cards` | F2 | 1-3 |
| `WS /translator/session` | F14 | 6-1 |
| `/srs/*`, `/kanji/:char` | F3, F4, F5 | 2-1..2-4 |
| `/grammar/*` | F6 | 3-1, 3-2 |
| `/tutor/ask` | F7 | 3-3 |
| `/lessons/*`, `/admin/chapters/*`, `/admin/exercises/*` | F15 | — |
| `/reader/*` | F8 | 4-1, 4-2 |
| `/admin/*`, `/dashboard` | F13 | 5-1, 5-2 |

> Backend implements this in [`14`](14-rest-srs-reader.md)–[`15`](15-rest-library-admin-dashboard.md) +
> [`48-realtime-tutor-websocket.md`](48-realtime-tutor-websocket.md); frontend consumes it in
> [`frontend/03-state-and-api-client.md`](../../frontend/docs/05-api-client-and-types.md).
> Next: [`05-security-auth-quota.md`](12-security-and-quota.md).
