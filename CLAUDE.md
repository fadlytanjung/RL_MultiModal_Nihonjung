# CLAUDE.md — RL_Multimodal_Nihonjung (repo root)

This repo is an **LLM model comparison**. It contains two identical starting checkpoints of the
NihonJung app:

- `Gemini_Nihonjung/`: worked on by Gemini (API :8080, PWA :5173)
- `Astra_Nihonjung/`: worked on by Astra (API :8081, PWA :5174)

## Rules for any agent working here
1. **Work only inside your assigned checkpoint folder.** Never read from or copy code out of the
   sibling folder. That would contaminate the comparison.
2. Follow the checkpoint's own `CLAUDE.md` (and its `backend/` + `frontend/` `CLAUDE.md`) for
   all product and architecture guardrails.
3. **Don't change ports** (`backend/Makefile` `API_PORT`, `frontend/vite.config.ts`
   `DEFAULT_DEV_PORT`, the `.env` files). Both checkpoints run at the same time.
4. Both checkpoints share the local Postgres DB `nihonjung`. **Don't add migrations or reset
   the DB** unless the task explicitly asks for it.
