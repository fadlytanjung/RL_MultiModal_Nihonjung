## What & why

<!-- Link the feature / story / spec this implements, e.g. F1 · backend/docs/47 -->

## How it was tested

- [ ] `backend`: `uv run ruff check . && uv run mypy app && uv run pytest -q`
- [ ] `frontend`: `pnpm run typecheck`
- [ ] Tested in the browser (mobile width) if UI changed

## Checklist

- [ ] Spec / API contract updated if behaviour or fields changed (`backend/docs/10-api-contract.md`)
- [ ] No secrets, personal data or local paths committed
- [ ] New UI honours `prefers-reduced-motion` and stays WCAG-AA
- [ ] No JLPT level surfaced in the UI
