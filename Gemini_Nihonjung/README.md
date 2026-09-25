<div align="center">

<img src="frontend/static/logo.svg" alt="NihonJung logo" width="96" />

# NihonJung

**Your Japanese companion for travel, work & life in Japan.**

A mobile-first PWA that turns *your own* Japanese study materials into lessons, a kanji SRS
deck, and a live voice interpreter — grounded with RAG, gamified like your favourite language
app, and cheap enough to self-host for you and a few friends.

[![CI](https://github.com/fadlytanjung/RL_Multimodal_Nihonjung/actions/workflows/ci.yml/badge.svg)](https://github.com/fadlytanjung/RL_Multimodal_Nihonjung/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![React 19](https://img.shields.io/badge/react-19-61DAFB?logo=react&logoColor=black)
![PWA](https://img.shields.io/badge/PWA-installable-5A0FC8)

</div>

> **Model-comparison checkpoint: `Gemini_Nihonjung`.** This folder is the copy of NihonJung that
> **Gemini** works on. Locally it runs on **API `:8080`** and **PWA `:5173`**, sharing the local
> Postgres DB with the other checkpoint. See the [root README](../README.md) for how to run both
> side by side.

---

## Why NihonJung?

Generic apps teach generic Japanese. If you are studying from a course book, a school's
modules, or your own notes, you end up juggling PDFs, flashcards and a translator app.
NihonJung ingests **your** materials once and builds everything on top of them:

- **Nothing invented.** Lessons, explanations and example sentences are grounded in your
  ingested sources (RAG over Qdrant). The LLM explains; it doesn't make up a curriculum.
- **Built for real situations.** It's pitched as a practical companion for travel, work and
  daily life, not as exam prep.
- **Safe to share.** Google sign-in with an email allowlist, roles, and **server-enforced
  per-user audio/token quotas**, so testers can't run up your bill.

## Features

| | Feature | What you get |
|---|---|---|
| 📚 | **Lessons** | A guided path of chapters built from a pre-generated, reviewed exercise bank (grammar, reading, vocab), played in a Duolingo-style lesson player. |
| 🈶 | **Kanji SRS** | FSRS-scheduled review deck with rich cards: readings, meanings, mnemonics, stroke-order animation, compounds and a spoken-reading drill. |
| 🎙️ | **Live translator** | Real-time voice interpreter (ID/EN ⇄ JA) over WebSocket, with a saved conversation history and audio replay. |
| 📥 | **Material ingestion** | Upload PDFs or images → parser (LlamaParse or Landing AI) → our own IR → chunks + Gemini embeddings → Qdrant. Kanji cards are extracted multimodally. |
| 🔥 | **Gamification** | Streaks, XP, 級 ranks and a "genki" mascot vibe, with full `prefers-reduced-motion` support. |
| 📊 | **Dashboard & admin** | Personal progress dashboard, plus an admin console for the allowlist, quotas, usage, and a content studio to review generated exercises. |
| 🔔 | **Notifications** | Realtime in-app notifications fanned out via Pub/Sub. |
| 🌏 | **Bilingual UI** | Indonesian and English UI and glosses, with cross-lingual retrieval. |

**Next up:** 🗣️ **AI Tutor (F1)**, a grounded, quota-bounded voice conversation partner. See
the specs in [`backend/docs/47`](backend/docs/47-realtime-tutor-agent.md),
[`48`](backend/docs/48-realtime-tutor-websocket.md) and
[`frontend/docs/35`](frontend/docs/35-feature-ai-tutor-realtime.md). Contributions welcome!

## Architecture

```mermaid
flowchart LR
    users([Learners]) -->|Google login| PWA["PWA<br/>React 19 + Vite"]
    PWA -->|REST and WebSocket| API["FastAPI on Cloud Run<br/>auth + quota guard"]
    API --> PG[("Postgres<br/>users, quotas, SRS, lessons")]
    API --> QD[("Qdrant<br/>vectors + source metadata")]
    API --> LLM["Gemini<br/>chat, embeddings, Live audio"]
    API --> TTS["ElevenLabs<br/>kanji TTS"]
    Materials[("Your PDFs + images")] --> Ingest["Ingestion pipeline"]
    Ingest --> QD
    Ingest --> PG
    Ingest --> LLM
```

Key decisions are captured as ADRs in
[`backend/docs/02-tech-stack-and-decisions.md`](backend/docs/02-tech-stack-and-decisions.md) and
[`frontend/docs/01-architecture-and-decisions.md`](frontend/docs/01-architecture-and-decisions.md).
Highlights:

- **No secrets in the browser.** Voice and translation are proxied through the API.
- **The vector schema is ours.** Parsers map into our own IR (`schemas/ir.py`), so swapping
  LlamaParse ⇄ Landing AI is a new adapter, never a Qdrant migration.
- **Tenant isolation.** Every Qdrant search and shared-content read is filtered by
  `visibility` / `owner_id`.
- **All LLM calls go through one provider module** (`app/providers/llm.py`, LangChain + LangGraph).

## Tech stack

| Layer | Tech |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, Zustand, Motion, hanzi-writer, wanakana |
| Backend | Python 3.12, FastAPI, SQLAlchemy (async) + Alembic, Pydantic v2, LangChain / LangGraph, FSRS |
| Data | PostgreSQL 16, Qdrant, Google Cloud Storage, Pub/Sub |
| AI | Google Gemini (text, embeddings, Live audio), ElevenLabs TTS, LlamaParse / Landing AI ADE, Tavily (optional) |
| Infra | Cloud Run + Cloud Build (API), Firebase Hosting (PWA), Secret Manager, GitHub Actions CI |

## Repository layout

```
.
├── backend/          FastAPI service, ingestion pipeline, migrations, tests
│   ├── app/          api · services · repositories · models · schemas · providers · jobs
│   ├── docs/         backend + shared-infra specs (API contract, schema, ADRs …)
│   └── scripts/      ingestion, enrichment and maintenance CLIs
├── frontend/         React PWA
│   ├── src/          app · pages · features · entities · shared
│   ├── docs/         PWA specs (design system, features, wireframes …)
│   └── design-guide/ brand tokens, component previews, UI kit
├── docs/             product vision: overview, architecture, features, story plan
└── scripts/          GCP setup and deploy helpers
```

## Getting started

### Prerequisites

- Python **3.12** + [`uv`](https://docs.astral.sh/uv/)
- Node **20** + `pnpm` (`corepack enable`)
- PostgreSQL **16** running locally (`psql`, `createdb` on your PATH)
- API keys: **Gemini** (required), **Qdrant** (a free cloud cluster or local Docker), a
  **Google OAuth client ID** for sign-in, and **LlamaParse** if you want to ingest PDFs.
  ElevenLabs, Landing AI, LangSmith and Tavily are optional.

### 1. Backend (API on `:8080`)

```bash
cd backend
cp .env.example .env      # fill in DATABASE_URL, QDRANT_*, GEMINI_API_KEY, GOOGLE_OAUTH_CLIENT_ID, JWT_SECRET, ADMIN_EMAILS
make install              # uv sync
make db-reset             # create the local 'nihonjung' DB, run migrations, seed kana
make dev                  # http://127.0.0.1:8080  (OpenAPI docs at /docs)
```

### 2. Frontend (PWA on `:5173`)

```bash
cd frontend
cp .env.example .env      # VITE_DEV_PORT, VITE_API_BASE_URL, VITE_GOOGLE_CLIENT_ID
pnpm install
pnpm dev                  # http://localhost:5173
```

Sign in with a Google account listed in `ADMIN_EMAILS` / `ALLOWED_EMAILS`.

### 3. Add your materials

NihonJung ships **no study content** (course books are copyrighted), so bring your own:

```bash
cd backend
make ingest ARGS='"/path/to/your-module.pdf" --page-start 1 --page-end 10'
KANJI_DIR=/path/to/kanji-cards make ingest-kanji ARGS='--dry-run'
make load-kanjidic        # enrich kanji from KANJIDIC2
make verify               # inspect what landed in Qdrant
```

Or upload from the admin console in the app. See
[`backend/README.md`](backend/README.md) for the full ingestion guide.

### Checks

```bash
cd backend  && uv run ruff check . && uv run mypy app && uv run pytest -q
cd frontend && pnpm run typecheck
```

## Documentation

This project uses **specs-driven development**: the docs are the source of truth, and code
implements them.

| Start here | For |
|---|---|
| [`docs/00-overview.md`](docs/00-overview.md) | Vision, design principles, documentation map |
| [`docs/02-features.md`](docs/02-features.md) | Feature catalogue (F1–F15) with acceptance criteria |
| [`backend/docs/00-overview.md`](backend/docs/00-overview.md) | Backend spec index |
| [`backend/docs/10-api-contract.md`](backend/docs/10-api-contract.md) | The FE ⇄ BE API contract |
| [`frontend/docs/00-overview.md`](frontend/docs/00-overview.md) | Frontend spec index |
| [`frontend/docs/26-wireframes-and-ux-flows.md`](frontend/docs/26-wireframes-and-ux-flows.md) | UX flows and wireframes |

The `CLAUDE.md` files hold the project guardrails for AI coding agents, and they're a handy
cheat-sheet for humans too.

## Deploying your own instance

The reference deployment runs on Google Cloud (`asia-southeast1`): the API on Cloud Run via
[`cloudbuild.yaml`](cloudbuild.yaml), the PWA on Firebase Hosting via
[`frontend/cloudbuild.yaml`](frontend/cloudbuild.yaml), and the whole backend env stored as a
single Secret Manager secret. Start with [`scripts/setup-gcp.sh`](scripts/setup-gcp.sh) and
[`backend/docs/28-deployment-cloudbuild-cloudrun.md`](backend/docs/28-deployment-cloudbuild-cloudrun.md).
Resource names default to `nihonjung…`; override `PROJECT` / `_REGION` to use your own.

## Contributing

Contributions are very welcome, whether that's the AI Tutor, bug fixes, docs, or
translations. Please read [`CONTRIBUTING.md`](../CONTRIBUTING.md) first. For security issues,
see [`SECURITY.md`](../SECURITY.md) and please **don't** open a public issue.

## License

[MIT](../LICENSE) © Fadly Tanjung. Fonts are served from Google Fonts under the SIL Open Font
License. Kanji stroke data (KanjiVG) and dictionary data (KANJIDIC2) keep their own licenses
and are fetched by the loader scripts, not bundled.
