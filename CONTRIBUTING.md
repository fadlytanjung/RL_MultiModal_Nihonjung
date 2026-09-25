# Contributing to NihonJung

Thanks for helping! Whether it's a bug fix, a feature, docs, or a translation, contributions
are welcome. This guide covers how the project is organised and what a good PR looks like.

> **Repo layout:** the app lives twice, in [`Gemini_Nihonjung/`](Gemini_Nihonjung/) and
> [`Astra_Nihonjung/`](Astra_Nihonjung/), as identical starting checkpoints for an LLM
> model comparison (see the [README](README.md)). Paths below are shown for the Gemini copy;
> the Astra copy has the same structure. **Keep a PR inside one checkpoint** unless it's a
> shared fix (a bug or security fix) that both copies need.

## Ground rules

NihonJung uses **specs-driven development**: the markdown specs describe the intended
behaviour, and code implements them.

1. **Spec first for anything non-trivial.** Find the relevant doc (see the maps in
   [`backend/docs/00-overview.md`](Gemini_Nihonjung/backend/docs/00-overview.md) and
   [`frontend/docs/00-overview.md`](Gemini_Nihonjung/frontend/docs/00-overview.md)). If your change alters
   behaviour, update the spec in the same PR. For a new feature, open an issue to discuss it
   first.
2. **The API contract is the boundary.**
   [`backend/docs/10-api-contract.md`](Gemini_Nihonjung/backend/docs/10-api-contract.md) is the source of truth
   for the frontend and backend. JSON is `snake_case`, IDs are UUIDv7, and frontend wire types
   (`frontend/src/entities/*/types.ts`) mirror the contract by hand.
3. **Tests trace to acceptance criteria.** Name or comment tests after the feature/story AC
   they cover (`F3`, story `2-1`, …).
4. **Follow the layer structure.** Backend:
   [`backend/docs/03-project-structure.md`](Gemini_Nihonjung/backend/docs/03-project-structure.md). Frontend:
   [`frontend/docs/02-project-structure.md`](Gemini_Nihonjung/frontend/docs/02-project-structure.md). Don't drop
   flat modules into `app/` root.

The full list of guardrails lives in each checkpoint's
[`CLAUDE.md`](Gemini_Nihonjung/CLAUDE.md), [`backend/CLAUDE.md`](Gemini_Nihonjung/backend/CLAUDE.md) and
[`frontend/CLAUDE.md`](Gemini_Nihonjung/frontend/CLAUDE.md). They're
written for AI coding agents but apply to humans too.

## Non-negotiables

- **No secrets in the browser or in git.** Only `VITE_*` public config reaches the PWA; voice
  and translator traffic is proxied through the API. Never commit `.env` files.
- **Quotas before metered calls.** Any new Gemini / ElevenLabs / parser call must go through the
  quota guard.
- **Tenant isolation.** Every Qdrant search and shared-content read filters on
  `visibility` / `owner_id`.
- **All LLM calls go through `app/providers/llm.py`.** No raw REST calls to Gemini.
- **Migrations:** one table per migration file, timestamp-named, `op.*` builders only (no raw
  SQL). Create one with `make revision m="add x"`.
- **UI:** mobile-first (desktop is the same UI centred at `max-w-[480px]`), WCAG-AA, honours
  `prefers-reduced-motion`, and **never shows a JLPT level** (N5/N4) to users.
- **No copyrighted study material** in the repo. Tests use synthetic fixtures.

## Local setup

See the [README](README.md) for running both checkpoints side by side. For one checkpoint:

```bash
cd Gemini_Nihonjung/backend  && cp .env.example .env && make install && make db-reset && make dev
cd Gemini_Nihonjung/frontend && cp .env.example .env && pnpm install && pnpm dev
```

## Before you open a PR

```bash
make check   # ruff + mypy + pytest + tsc, for both checkpoints
```

CI runs the same checks for both checkpoints on every PR.

## Pull requests

- Keep PRs focused. One feature or fix per PR is much easier to review.
- Use a descriptive branch name (`feat/ai-tutor-ws`, `fix/kanji-due-order`, `docs/…`).
- Fill in the PR template: what and why, the linked spec, and how you tested.
- For UI changes, add a screenshot or short clip at mobile width.

## Good first areas

- **AI Tutor (F1)**, the next big milestone. Specs:
  [`backend/docs/47`](Gemini_Nihonjung/backend/docs/47-realtime-tutor-agent.md),
  [`48`](Gemini_Nihonjung/backend/docs/48-realtime-tutor-websocket.md),
  [`frontend/docs/35`](Gemini_Nihonjung/frontend/docs/35-feature-ai-tutor-realtime.md).
- **Frontend tests.** The PWA has no unit test runner wired up yet (`pnpm test` is a stub);
  see [`frontend/docs/23-testing.md`](Gemini_Nihonjung/frontend/docs/23-testing.md).
- **Docs.** Fix typos, clarify setup steps, or translate UI strings.

## Security

Found a vulnerability? Please follow [`SECURITY.md`](SECURITY.md) and don't open a public issue.

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
