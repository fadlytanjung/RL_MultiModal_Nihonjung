# CLAUDE.md — NihonJung (root guardrails)

**NihonJung** is a private, RAG-grounded Japanese-learning **PWA** for the owner + a few
allowlisted testers. We do **Specs-Driven Development (SDD)**: specs live in the docs; code
implements them. The core product is **built** (auth, quotas, ingestion, lessons F15, kanji
SRS/rich review, translator F14, notifications, dashboard, admin); the next milestone is
**F1 AI Tutor** (`backend/docs/47`+`48`, `frontend/docs/35`).

## What this is (user-facing positioning)
A practical **"Japanese companion for travel, work & life in Japan."** **Never surface a JLPT
level (N4/N5) in the UI.** JLPT is internal-only metadata (the `jlpt` field) for grounding —
not a user label. Copy is friendly/encouraging, never academic. (See `docs/00-overview.md`.)

## Where the specs live (read before building)
- **`docs/`** — vision tier only (`00-04`): overview, architecture, features (F1–F15), story
  plan, resources. Start at [`docs/00-overview.md`](docs/00-overview.md).
- **`backend/docs/`** — all backend + shared infra specs (`00-48`). Index:
  [`backend/docs/00-overview.md`](backend/docs/00-overview.md). The **shared API contract** is
  [`backend/docs/10-api-contract.md`](backend/docs/10-api-contract.md) (FE/BE source of truth).
- **`frontend/docs/`** — all PWA specs (`00-35`). Index:
  [`frontend/docs/00-overview.md`](frontend/docs/00-overview.md). UX sketches:
  [`frontend/docs/26-wireframes-and-ux-flows.md`](frontend/docs/26-wireframes-and-ux-flows.md).
- **ADRs** (decisions): `backend/docs/02-tech-stack-and-decisions.md` (ADR-001…014) +
  `frontend/docs/01-architecture-and-decisions.md` (ADR-F1…F8).

## Global rules (do not violate)
1. **Contract is the boundary.** Neither side invents fields; JSON is `snake_case`; IDs are
   UUIDv7. FE wire types are hand-maintained in `entities/*/types.ts`, mirroring the contract.
2. **No secrets in the browser** (ADR-004). Voice + translator are proxied through the api;
   keys live only in GCP Secret Manager. `backend/.env` is gitignored (`backend/.env.example`
   is the template).
3. **Quotas are the cost defense** (server-side, per-user audio/token). Enforce before metered
   calls; meter audio mid-stream.
4. **Tenant isolation:** every Qdrant search + shared-content read MUST include the
   `visibility/owner_id` filter (ADR-009).
5. **Region = `asia-southeast1` (Singapore)** (ADR-012). **All cloud resources are named
   `nihonjung…`** (project `nihonjung`, db `nihonjung`, Qdrant collection `nihonjung_materials`,
   bucket `nihonjung-materials`, services `nihonjung-*`) — see `backend/docs/28` §2.
6. **Mobile-first PWA**; on desktop the same UI is **centered at `max-w-[480px]`** (no separate
   desktop layout).
7. **Fancy but accessible UI** (Duolingo-inspired, Japanese-themed gamification: streak/XP/級
   ranks/genki). Everything honors `prefers-reduced-motion` + WCAG-AA + 60fps. See
   `frontend/docs/25-motion-and-gamification.md`.
8. **Tests trace to ACs** (features F1–F14, stories 0-1…6-1).
9. **Code lives in its layer** — follow each pillar's `…/docs/0X-project-structure.md`; never
   dump flat modules in `app/` root (add a `utils/`/`shared/` **folder** if needed).
10. **The vector schema is ours, not the parser's.** Ingestion maps **parser native → our IR
    (`schemas/ir.py`) → our `ChunkPayload` (`schemas/vector.py`)** → Qdrant. Swapping parsers =
    a new adapter only; never reshape Qdrant to a parser's payload (ADR-013/014).
11. **One table per migration file**; `op.*` builders only (no raw SQL); timestamp-named.
12. **All LLM calls go through `app/providers/llm.py`** (LangChain `with_structured_output` +
    genai-SDK embeddings) — **no raw curl/REST** to Gemini (ADR-015).

## Build order (dependency-first)
Foundations (auth + quota + ingest + i18n) → **Lessons (F15) + Kanji** → Translator → Dashboard/Admin — all **built**. Next: **AI Tutor (F1)**. **Do not build** F7 RAG tutor, F8 reader, or F2 speaking→SRS cards — F15 is the grammar/reading path. See `docs/02-features.md` §Product scope decisions + `docs/03-story-plan.md`.

## Authoring conventions for the docs themselves
- Numbering is zero-padded + sequential per folder; cross-links are relative.
- **Mermaid (strict — these all break GitHub's renderer):** in `sequenceDiagram`, message text
  (after the first `:`) must NOT contain `;` (statement separator), a second `:`, `{`/`}`, or
  `|`; and `participant … as` labels must NOT contain `()`. In `flowchart`, quote any node
  label containing `/` (e.g. `["/admin/usage"]`). Keep message labels plain words/commas.
- Code blocks in `backend/docs`/`frontend/docs` are **normative** (intended implementation).

> Pillar specifics: [`backend/CLAUDE.md`](backend/CLAUDE.md) · [`frontend/CLAUDE.md`](frontend/CLAUDE.md).
