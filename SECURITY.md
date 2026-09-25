# Security Policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report privately via GitHub's
[**Report a vulnerability**](https://github.com/fadlytanjung/RL_Multimodal_Nihonjung/security/advisories/new)
form (Security tab → Advisories). Include the affected area, steps to reproduce and the impact
you expect. You should hear back within a few days.

## Scope

Particularly interesting areas:

- **Auth & allowlist**: Google ID-token verification, JWT/refresh-token handling, role checks.
- **Quotas**: any way to make metered Gemini / ElevenLabs calls without being charged against
  your own per-user quota.
- **Tenant isolation**: reading another user's materials, cards or history (Qdrant
  `visibility`/`owner_id` filters, shared-content reads).
- **Secrets**: anything that exposes API keys to the browser or logs.

## For people self-hosting

- Never commit `.env` files. Use `backend/.env.example` / `frontend/.env.example` as templates;
  in production the whole backend env lives in one Secret Manager secret.
- Set `JWT_SECRET` to a long random value (`openssl rand -hex 32`). The API refuses to start
  in production with the dev default.
- Keep `ALLOWED_EMAILS` / `ADMIN_EMAILS` tight, and set quotas before inviting testers.
