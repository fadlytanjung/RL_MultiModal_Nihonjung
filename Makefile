# RL_Multimodal_Nihonjung — run the two model checkpoints side by side.
#   Gemini_Nihonjung → API :8080 · PWA :5173
#   Astra_Nihonjung  → API :8081 · PWA :5174
# Both share the local Postgres DB `nihonjung` (see README.md).
.PHONY: help install gemini astra both gemini-api gemini-web astra-api astra-web check

help:
	@echo "make install  - uv sync + pnpm install in both checkpoints"
	@echo "make gemini   - run Gemini_Nihonjung (API :8080 + PWA :5173)"
	@echo "make astra    - run Astra_Nihonjung  (API :8081 + PWA :5174)"
	@echo "make both     - run all four processes in one terminal"
	@echo "make check    - lint/typecheck/test both checkpoints"

install:
	cd Gemini_Nihonjung/backend && uv sync
	cd Gemini_Nihonjung/frontend && pnpm install
	cd Astra_Nihonjung/backend && uv sync
	cd Astra_Nihonjung/frontend && pnpm install

gemini:
	$(MAKE) -j2 gemini-api gemini-web
astra:
	$(MAKE) -j2 astra-api astra-web
both:
	$(MAKE) -j4 gemini-api gemini-web astra-api astra-web

gemini-api:
	$(MAKE) -C Gemini_Nihonjung/backend dev
gemini-web:
	$(MAKE) -C Gemini_Nihonjung/frontend dev
astra-api:
	$(MAKE) -C Astra_Nihonjung/backend dev
astra-web:
	$(MAKE) -C Astra_Nihonjung/frontend dev

check:
	for d in Gemini_Nihonjung Astra_Nihonjung; do \
	  (cd $$d/backend && uv run ruff check . && uv run mypy app --no-error-summary && uv run pytest -q) && \
	  (cd $$d/frontend && pnpm run typecheck) || exit 1; \
	done
