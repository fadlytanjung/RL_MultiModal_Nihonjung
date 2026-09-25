<div align="center">

<img src="Gemini_Nihonjung/frontend/static/logo.svg" alt="NihonJung logo" width="88" />

# RL_Multimodal_Nihonjung

**Same app, same prompt, two models. Compare how LLMs evolve a real multimodal product UI.**

[![CI](https://github.com/fadlytanjung/RL_Multimodal_Nihonjung/actions/workflows/ci.yml/badge.svg)](https://github.com/fadlytanjung/RL_Multimodal_Nihonjung/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

</div>

---

This repo holds two identical starting checkpoints of
**[NihonJung](Gemini_Nihonjung/README.md)**, a RAG-grounded Japanese-learning PWA (lessons,
kanji SRS, live voice translator). Each checkpoint is handed to a different model, which
receives the **same prompts**. We then compare the UI and code each one produces, using
screenshots from the same local data.

| Folder | Model | API | PWA |
|---|---|---|---|
| [`Gemini_Nihonjung/`](Gemini_Nihonjung/) | Gemini | http://localhost:8080 | http://localhost:5173 |
| [`Astra_Nihonjung/`](Astra_Nihonjung/) | Astra | http://localhost:8081 | http://localhost:5174 |

Each checkpoint gets its own ports, so **both run at the same time**: send the prompt to both
models, run them in parallel, and compare the results side by side instead of waiting for one
to finish.

```mermaid
flowchart LR
    P["Same prompt"] --> G["Gemini session<br/>Gemini_Nihonjung/"]
    P --> A["Astra session<br/>Astra_Nihonjung/"]
    G --> GW["PWA :5173 → API :8080"]
    A --> AW["PWA :5174 → API :8081"]
    GW --> DB[("Local Postgres<br/>nihonjung")]
    AW --> DB
    GW --> S["Screenshots, side by side"]
    AW --> S
```

## Setup (once)

**Prerequisites:** Python 3.12 + [`uv`](https://docs.astral.sh/uv/), Node 20 + `pnpm`
(`corepack enable`), and PostgreSQL 16 running locally.

1. **Env files.** In each checkpoint, copy the templates. The ports are already set per folder.

   ```bash
   for d in Gemini_Nihonjung Astra_Nihonjung; do
     cp $d/backend/.env.example  $d/backend/.env
     cp $d/frontend/.env.example $d/frontend/.env
   done
   ```

   Fill in the same keys in both `backend/.env` files (Gemini, Qdrant, Google OAuth,
   `JWT_SECRET`, `ADMIN_EMAILS`, and optionally `GCS_CREDENTIALS_PATH`). Both point at the
   **same local database**:

   ```ini
   DATABASE_URL=postgresql+asyncpg://<you>@localhost:5432/nihonjung
   ```

   | Setting | Gemini | Astra |
   |---|---|---|
   | `backend/.env` → `PORT` / `FRONTEND_ORIGIN` | `8080` / `http://localhost:5173` | `8081` / `http://localhost:5174` |
   | `frontend/.env` → `VITE_DEV_PORT` | `5173` | `5174` |
   | `frontend/.env` → `VITE_API_BASE_URL` | `http://localhost:8080/api/v1` | `http://localhost:8081/api/v1` |
   | `frontend/.env` → `VITE_GOOGLE_REDIRECT_URI` | `http://localhost:5173/` | `http://localhost:5174/` |

2. **Google sign-in for the second port.** In Google Cloud Console → *APIs & Services →
   Credentials →* your OAuth web client, add `http://localhost:5174` to **Authorized
   JavaScript origins** and `http://localhost:5174/` to **Authorized redirect URIs**, next to
   the existing `5173` entries.

3. **Install and prepare the DB.**

   ```bash
   make install                               # uv sync + pnpm install in both folders
   make -C Gemini_Nihonjung/backend db-reset  # only for a fresh DB: migrate + seed kana
   ```

   Run migrations from **one** checkpoint only, because the database is shared.

4. **(Optional) Audio replay from GCS.** `backend/scripts/gcs-cors.json` already allows
   `localhost:5174`. Apply it with `make -C Gemini_Nihonjung/backend gcs-cors`.

## Run

```bash
make both      # all four processes in one terminal
# or, one checkpoint per terminal:
make gemini    # API :8080 + PWA :5173
make astra     # API :8081 + PWA :5174
```

Open http://localhost:5173 and http://localhost:5174 side by side, sign in with the same
account, and you'll see the same data in both.

## Comparison workflow

1. Start one coding session per model, with its working directory set to its own folder
   (`Gemini_Nihonjung/` or `Astra_Nihonjung/`).
2. Give both the **identical prompt**. Each model must edit only its own folder.
3. Let the dev servers hot-reload, then screenshot the same screen at the same viewport
   (mobile width, e.g. 390×844) in both browsers.
4. Commit each model's result separately (for example `gemini: …` / `astra: …`) so the history
   shows the diff each model produced.

## Shared vs. separate

| Resource | Shared? | Notes |
|---|---|---|
| Local Postgres `nihonjung` | **Shared** | Same data in both, so screenshots are comparable. If a model **adds a migration**, the other checkpoint's Alembic can't locate that revision. For schema experiments, give that checkpoint its own DB (`createdb nihonjung_astra` and set its `DATABASE_URL`). |
| Qdrant, GCS, Pub/Sub | Shared (cloud) | Pub/Sub uses one subscription per API process, so both backends receive every notification. |
| Code, `.venv`, `node_modules`, `.env` | Separate | Fully independent per folder. |
| Browser storage / service worker | Separate | Different ports are different origins. |

## Checks

```bash
make check     # ruff + mypy + pytest + tsc for both checkpoints (CI runs the same matrix)
```

## About the app

The product itself is documented inside each checkpoint. Start with
[`Gemini_Nihonjung/README.md`](Gemini_Nihonjung/README.md), then the specs in `docs/`,
`backend/docs/` and `frontend/docs/`.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT License](LICENSE)
