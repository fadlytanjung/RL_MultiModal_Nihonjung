# 02 — Tech Stack & Architecture Decisions

> Pinned versions plus the **ADRs** (Architecture Decision Records) behind each major
> choice. When a decision changes, append a new ADR rather than rewriting history.

---

## 1. Pinned stack (target versions)

> Versions are the intended floor at build start; lock exact versions in
> `pyproject.toml` / `package.json` and a lockfile. Verify latest stable before pinning
> (deep-research item).

### Backend
| Component | Package | Version (target) |
|-----------|---------|------------------|
| Language | Python | 3.12.x |
| Web framework | `fastapi` | ≥ 0.115 |
| ASGI server | `uvicorn[standard]` | ≥ 0.32 |
| Validation | `pydantic` + `pydantic-settings` | v2 (≥ 2.9) |
| DB driver | `asyncpg` | ≥ 0.30 |
| ORM / core | `sqlalchemy` | ≥ 2.0 (async) |
| Migrations | `alembic` | ≥ 1.13 |
| Vector client | `qdrant-client` | ≥ 1.12 |
| LLM SDK | `google-genai` | latest |
| SRS | `py-fsrs` | ≥ 4.x |
| Morphology | `fugashi` + `unidic-lite` (or `sudachipy`) | latest |
| Furigana | `jaconv` + JmdictFurigana data (kuroshiro on FE) | — |
| HTTP client | `httpx` | ≥ 0.27 |
| Parser fallback | `llama-cloud-services` (LlamaParse) | latest |
| Tests | `pytest`, `pytest-asyncio`, `respx`, `testcontainers` | latest |
| Lint/format/type | `ruff`, `mypy` | latest |

### Frontend
| Component | Package | Version (target) |
|-----------|---------|------------------|
| Framework | `react` + `react-dom` | 19.x |
| Build | `vite` | ≥ 6 |
| Language | `typescript` | ≥ 5.6 |
| Styling | `tailwindcss` | ≥ 4 |
| Routing | `react-router` | ≥ 7 |
| Server state | `@tanstack/react-query` | ≥ 5 |
| Client state | `zustand` | ≥ 5 |
| Forms | `react-hook-form` + `zod` | latest |
| i18n | `i18next` + `react-i18next` | latest |
| PWA | `vite-plugin-pwa` (Workbox) | latest |
| Offline store | `idb` | ≥ 8 |
| SRS | `ts-fsrs` | ≥ 4.x |
| Furigana render | `kuroshiro` + `kuroshiro-analyzer-kuromoji` | latest |
| Tests | `vitest`, `@testing-library/react`, `msw`, `@playwright/test` | latest |

---

## 2. ADRs

### ADR-001 — Qdrant Cloud for vectors, Postgres as system of record
**Status:** Accepted.
**Context:** Multi-user retrieval over bilingual N4 materials with heavy metadata
filtering (lesson, grammar point, owner, visibility, language).
**Decision:** Vectors + document-tracking payload in **Qdrant Cloud**; all relational/
transactional state (users, quotas, decks, cards, sessions, source registry, content
rows) in **Postgres**. Join key is `source_id`.
**Why not pgvector?** At multi-user scale with payload pre-filtering, Qdrant's HNSW +
payload indexes + int8 quantization give better recall/latency and operational headroom;
its free tier already covers the MVP corpus. Postgres stays authoritative.
**Consequences:** Two stores to keep consistent → ingestion writes both idempotently;
`source_id` is the contract. Reviews/voice are unaffected if Qdrant is down.

### ADR-002 — Accuracy-first Gemini tiering
**Status:** Accepted.
**Decision:** **Gemini 3 Flash** is the workhorse (RAG, drills, feedback, mnemonics);
**3 Pro** is reserved for hard contrastive grammar / nuanced correction; **3.1
Flash-Lite** for high-volume structured tasks (furigana validation, tagging);
`gemini-embedding-001` for embeddings; **Gemini Live native audio** for voice.
**Why:** Pay more where reliability matters; 3.x resolves tasks in fewer retries, so cost
per *successful* answer is competitive. All paths go through a provider interface so a
model can be swapped.
**Consequences:** A model-router maps task → model; see [`backend/08`](23-gemini-model-router-and-prompts.md).

### ADR-003 — One container image, two entrypoints
**Status:** Accepted.
**Decision:** `api` (Cloud Run service) and `ingest` (Cloud Run Job) share one image.
**Why:** Identical deps (parsers, embedders); avoids drift; simpler CI.
**Consequences:** Image carries NLP deps even for the API; acceptable size trade-off.

### ADR-004 — Voice is always proxied through the API
**Status:** Accepted.
**Decision:** The browser never holds a Gemini key or talks to Gemini Live directly. The
api terminates the client WebSocket and bridges to an upstream Live socket, metering
audio seconds server-side.
**Why:** Key safety + mandatory quota enforcement (the main cost defense).
**Consequences:** api must handle bidirectional streaming; +1 hop latency (kept low by the
Singapore region + streaming partials). Reused by the live translator (ADR-011). See
[`48`](48-realtime-tutor-websocket.md).

### ADR-005 — FSRS, server-authoritative, offline-optimistic
**Status:** Accepted.
**Decision:** FSRS (`py-fsrs` server, `ts-fsrs` client). The **server is authoritative**
on scheduling state; the client schedules optimistically offline and reconciles via a
sync endpoint (last-write-wins keyed by `reviewed_at`, server recomputes state).
**Why:** Offline reviews must not lose data; FSRS beats SM-2 (~20–30% fewer reviews).
**Consequences:** Need a deterministic merge; see [`backend/09`](24-srs-fsrs-service.md).

### ADR-006 — JSON-over-the-wire is `snake_case`; UUIDv7 keys
**Status:** Accepted.
**Decision:** DB columns and all API JSON use `snake_case`; primary keys are UUIDv7
(time-sortable). TS view-models may use `camelCase`, mapped at the client edge.
**Why:** One serialization convention end-to-end; UUIDv7 gives sortable, index-friendly,
non-enumerable IDs without a central sequence.
**Consequences:** A single `caseMapper` at the api-client boundary; documented in
[`frontend/03`](../../frontend/docs/05-api-client-and-types.md).

### ADR-007 — Supabase Auth (Google provider) as the default identity path
**Status:** Proposed (verify in [`05`](12-security-and-quota.md)).
**Decision:** Use Supabase (Postgres + Auth Google provider + Storage + pooler) to
minimize auth glue; allowlist + roles + quotas live in our own tables. Fallback: Neon +
Auth.js if we want scale-to-zero DB.
**Why:** Least code for OAuth; integrated pooler and storage.
**Consequences:** Couples auth to Supabase; abstracted behind our `AuthService` so a
swap to Auth.js is contained.

### ADR-008 — Furigana is regenerated deterministically, never trusted from PDFs
**Status:** Accepted.
**Decision:** Strip scraped ruby (which garbles, e.g. `変へん`); regenerate readings from
morphology (fugashi/Sudachi) + JmdictFurigana, validated by Flash-Lite on ambiguity.
**Why:** Bilingual PDFs corrupt ruby; correctness is non-negotiable for a reading tool.
**Consequences:** The furigana stage runs **after** the parser-agnostic normalize step
(ADR-013) on plain text, so it's independent of which parser produced the layout; see
[`19-ingestion-parse-furigana.md`](19-ingestion-parse-furigana.md).

### ADR-009 — Single Qdrant collection, multi-tenant by payload filter
**Status:** Accepted.
**Decision:** One collection `nihonjung_materials`; isolate tenants via `owner_id` + `visibility`
payload filters, not per-user collections.
**Why:** Testers mostly share the owner's corpus (`visibility=shared`); per-user
collections would explode ops with no benefit.
**Consequences:** Every search MUST include the visibility/owner filter; enforced in the
retrieval service, not optional. See [`backend/04`](09-qdrant-collection-and-client.md).

### ADR-010 — Feature-sliced frontend, contract-typed
**Status:** Accepted.
**Decision:** Organize the PWA by feature slice (`features/speaking`, `features/kanji`…)
with shared `entities/` and `shared/`; types are generated/derived from the API contract.
**Why:** Each MVP feature is independently shippable and testable.
**Consequences:** See [`frontend/01`](../../frontend/docs/02-project-structure.md).

### ADR-011 — Live Speech Translator reuses the voice proxy, but is ungrounded
**Status:** Accepted.
**Context:** A new feature (F14): a real-time two-way **interpreter** for talking to staff
/ 日本人 — speak ID/EN, see/hear Japanese, and vice-versa, with live captions.
**Decision:** Implement the translator on the **same WebSocket proxy + quota metering** as
voice (ADR-004), but with a **translation config/persona** instead of a tutor persona, and
**no RAG/corpus filter** — it must faithfully interpret arbitrary real-world speech, not
restrict to N4 materials. Direction is swappable mid-session.
**Why:** Maximal reuse of the streaming + key-safety + metering machinery; teaching-grounding
would actively harm interpretation fidelity.
**Consequences:** A second WS route `/translator/session` with its own message schema;
`session_mode='translator'`; sessions can be ephemeral (privacy) or saved. See
[`backend/13`](17-translator-websocket.md) and
[`frontend/11`](../../frontend/docs/13-feature-translator.md).

### ADR-012 — GCP runtime region is `asia-southeast1` (Singapore)
**Status:** Accepted.
**Context:** The owner relocates to Tokyo in September, which tempted a Tokyo
(`asia-northeast1`) region. But physical user location ≠ best deploy region for a small,
CDN-fronted PWA.
**Decision:** Pin **all GCP runtime (Cloud Run service + ingest job + Secret Manager + GCS)
to `asia-southeast1` (Singapore)**. Static assets stay on a global CDN; Postgres/Qdrant are
managed regionally (Qdrant cluster already in SEA/`australia-southeast1`).
**Why:** Singapore is a stable, central SEA/JP hub with full Cloud Run + Gemini
availability and proximity to current data + testers; CDN makes client latency
region-independent; avoids a migration if plans change.
**Consequences:** Region constants and deploy commands use `asia-southeast1` everywhere
(see [`06`](26-environment-and-config.md), [`07`](28-deployment-cloudbuild-cloudrun.md)). Revisit only if
Live audio latency from Japan proves unacceptable in testing (deep-research item).

### ADR-013 — Parser-agnostic ingestion via a normalized intermediate representation (IR)
**Status:** Accepted.
**Context:** The corpus is parsed today by **LlamaParse** (agentic layout parser — rich
`pages[].items[]` with type/level/bbox/table html·csv). We must be able to **swap parsers**
later (Gemini multimodal, Docling, a better agentic parser) without rewriting ingestion.
**Decision:** Ingestion does **not** depend on any parser's output shape. Each parser is a
`ParserProvider` adapter that maps its native result into one **normalized IR**
(`ParsedDocument` of ordered `Block`s with type, text, md, level, bbox, table data,
`section_path`). Everything downstream (normalize → furigana → enrich → chunk → embed →
upsert) consumes only the IR.
**Why:** Decouples the volatile parser from the stable pipeline → cheap to scale/swap
parsers; LlamaParse is "best effort, non-deterministic" and we treat its result as input,
not contract.
**Consequences:** A thin `LlamaParseProvider` now; the IR is the real interface. See
[`18-ingestion-overview-and-job.md`](18-ingestion-overview-and-job.md),
[`19-ingestion-parse-furigana.md`](19-ingestion-parse-furigana.md),
[`25-providers-and-integrations.md`](25-providers-and-integrations.md).

### ADR-014 — Qdrant chunks are self-contained and **mergeable** (vector store as content store)
**Status:** Accepted.
**Context:** We want retrieval to return precise chunks **and** be able to reconstruct
larger coherent passages/sections/whole documents from the vector store — because each
chunk already carries full text + structure + metadata.
**Decision:** Every Qdrant point is **self-contained**: payload holds the full chunk `md`
(incl. tables as md/html/csv), the `section_path` (heading hierarchy), `chunk_index`,
`prev_chunk_id`/`next_chunk_id` (doc-order linked list), `block_ids`, page + bbox, and all
doc-tracking fields. This lets us **merge back** neighbors or a whole `section_path`/
`source_id` by ordered concatenation — no re-fetch from the source file.
**Why:** Better answers (expand a hit to its full section), and the store becomes the
durable, queryable representation of the corpus, resilient to losing the original parse.
**Consequences:** Larger payloads (fine — Qdrant payload on disk); the chunker emits the
linked-list + section metadata; the retrieval service offers neighbor/section expansion.
See [`09-qdrant-collection-and-client.md`](09-qdrant-collection-and-client.md),
[`20-ingestion-chunk-embed-upsert.md`](20-ingestion-chunk-embed-upsert.md),
[`22-rag-retrieval-service.md`](22-rag-retrieval-service.md).

### ADR-015 — All LLM access goes through LangChain / LangGraph (typed, structured)
**Status:** Accepted.
**Context:** Calling the Gemini REST API by hand returns untyped JSON that must be parsed
defensively, and our agentic features (tutor, drills, structured extraction) need tool/agent
orchestration.
**Decision:** Every **text/generation** call goes through a single `app/llm.py` `LLMProvider`
built on **LangChain `ChatGoogleGenerativeAI`**; prefer `LLMProvider.structured(Schema)` for
**type-safe Pydantic output** (`with_structured_output`). Multi-step/agent flows are built as
**LangGraph** graphs that consume these models. **Embeddings** use the typed `google-genai`
SDK (`Embeddings.embed_documents/embed_query`). **No raw `httpx`/curl to Gemini for
generation.** The provider is model-agnostic (`GEMINI_MODEL` env; OpenAI swap is a one-liner).
**Why:** Type safety, reliable structured output, and a standard agent runtime; avoids brittle
hand-parsing.
**Consequences:** Deps add `langchain-core`, `langchain-google-genai`, `langgraph`,
`google-genai`. The earlier raw-REST embedding/router design is superseded. See
[`23-gemini-model-router-and-prompts.md`](23-gemini-model-router-and-prompts.md) and
[`25-providers-and-integrations.md`](25-providers-and-integrations.md).

### ADR-016 — Per-language records via LLM translation at ingest (not single embedding space)
**Status:** Accepted (supersedes the "one multilingual embedding space" note in
[`04-data-architecture.md`](04-data-architecture.md) §4).
**Context:** Materials are authored in one language (e.g. **id**) with Japanese examples. A UI
that lets the user pick **id** or **en** must return results in that language; relying purely
on cross-lingual embedding retrieval gave weak/empty matches in practice.
**Decision:** The materials **owner declares** the `source_lang` and an optional
`translate_to: ["en", …]` at ingest. After parse→IR→chunk (source lang), we **LLM-translate
each chunk** (preserving Japanese; translating only the prose/glosses) and store a **separate
Qdrant record per language**, each tagged `lang`. Retrieval filters by the UI `lang`.
Translation is **per-chunk** (bounded concurrency) — never a whole document in one invoke
(context limit). Point ids are content + language scoped.
**Why:** Reliable same-language retrieval + display; keeps Japanese intact; owner controls
which languages exist.
**Consequences:** ~N× records + translation cost per added language (opt-in via `translate_to`).
See [`19-ingestion-parse-furigana.md`](19-ingestion-parse-furigana.md),
[`20-ingestion-chunk-embed-upsert.md`](20-ingestion-chunk-embed-upsert.md) and `jobs/pipeline/translate.py`.

### ADR-017 — Source files in GCS; one Secret Manager secret = the entire env
**Status:** Accepted.
**Decision (storage):** On ingest we store the **artifact** (the sliced PDF for a page range,
or the file as-is) in GCS (`gs://nihonjung-materials/sources/<cache_key>`) and keep
`sources.gcs_path`. Upload is best-effort in dev (ADC); skipped with a warning if creds absent.
**Decision (secrets):** **One** Secret Manager secret (**`nihonjung-env`**) holds the *whole*
`.env`, not one secret per variable. Cloud Run mounts it as a file and the app loads it via
`ENV_FILE` (`app/core/config.py`); locally `ENV_FILE` defaults to `backend/.env`. Push with
`make secret-push`.
**Why:** Simple, one artifact to manage/rotate; mirrors local `.env` exactly → easy deploys.
**Consequences:** Deploy mounts a single secret + sets `ENV_FILE`; see
[`28-deployment-cloudbuild-cloudrun.md`](28-deployment-cloudbuild-cloudrun.md).

---

## 3. Decision index → affected docs

| ADR | Primary docs |
|-----|--------------|
| 001 Qdrant/PG split | [`03`](04-data-architecture.md), [`backend/02`](05-database-schema.md), [`backend/04`](09-qdrant-collection-and-client.md) |
| 002 Gemini tiering | [`backend/08`](23-gemini-model-router-and-prompts.md), `/04-resources.md` |
| 003 One image | [`backend/01`](03-project-structure.md), [`07`](28-deployment-cloudbuild-cloudrun.md) |
| 004 Voice proxy | [`48`](48-realtime-tutor-websocket.md), [`12`](12-security-and-quota.md) |
| 005 FSRS sync | [`backend/09`](24-srs-fsrs-service.md), [`frontend/04`](../../frontend/docs/10-offline-sync-indexeddb.md) |
| 006 snake_case/UUIDv7 | [`04`](10-api-contract.md), [`backend/02`](05-database-schema.md) |
| 007 Supabase Auth | [`05`](12-security-and-quota.md) |
| 008 Furigana | [`backend/07`](18-ingestion-overview-and-job.md) |
| 009 Single collection | [`backend/04`](09-qdrant-collection-and-client.md) |
| 010 Feature slices | [`frontend/01`](../../frontend/docs/02-project-structure.md) |
| 011 Live translator | [`backend/13`](17-translator-websocket.md), [`frontend/11`](../../frontend/docs/13-feature-translator.md) |
| 012 Singapore region | [`06`](26-environment-and-config.md), [`07`](28-deployment-cloudbuild-cloudrun.md) |
| 013 Parser-agnostic IR | [`18`](18-ingestion-overview-and-job.md), [`19`](19-ingestion-parse-furigana.md), [`25`](25-providers-and-integrations.md) |
| 014 Mergeable chunks | [`09`](09-qdrant-collection-and-client.md), [`20`](20-ingestion-chunk-embed-upsert.md), [`22`](22-rag-retrieval-service.md) |
| 015 LangChain/LangGraph LLM | [`23`](23-gemini-model-router-and-prompts.md), [`25`](25-providers-and-integrations.md) |
| 016 Per-language records (translate at ingest) | [`19`](19-ingestion-parse-furigana.md), [`20`](20-ingestion-chunk-embed-upsert.md), [`04`](04-data-architecture.md) |
| 017 GCS source files + one env secret | [`28`](28-deployment-cloudbuild-cloudrun.md), [`26`](26-environment-and-config.md) |

> Next: [`03-data-architecture.md`](04-data-architecture.md).
