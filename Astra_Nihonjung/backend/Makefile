.PHONY: install dev migrate revision db-reset seed-kana reset-usage ingest ingest-kanji enrich-kanji import-kanjivg load-kanjidic reprocess-failed verify lint fmt help bucket gcs-cors secret-push pubsub

# Local API port (Gemini 8080 / Astra 8081) so both checkpoints run side by side.
API_PORT ?= 8081
PROJECT ?= nihonjung
REGION  ?= asia-southeast1

help:
	@echo "make install   - install deps (uv sync)"
	@echo "make db-reset  - drop+create local 'nihonjung' DB, run migrations, seed kana"
	@echo "make seed-kana - (re)seed the hiragana/katakana master table"
	@echo "make reset-usage [EMAIL=you@example.com] - clear today's usage counters (dev)"
	@echo "make migrate   - alembic upgrade head"
	@echo "make revision m=\"msg\" - create a new (timestamp-named) migration"
	@echo "make dev       - run the API on :$(API_PORT) with reload"
	@echo "make ingest [ARGS=...] - ingest a doc, e.g. ARGS='"/path/file.pdf" --page-start 1 --page-end 5'"
	@echo "make ingest-kanji [ARGS=...] - ingest kanji image cards from $$KANJI_DIR (default data/kanji)"
	@echo "make verify    - inspect the Qdrant collection"
	@echo "make lint / make fmt"

install:
	uv sync

dev:
	uv run uvicorn app.main:app --host 127.0.0.1 --port $(API_PORT) --reload

migrate:
	uv run alembic upgrade head

revision:
	uv run alembic revision -m "$(m)"

db-reset:
	-psql -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='nihonjung' AND pid<>pg_backend_pid();" >/dev/null 2>&1
	dropdb --if-exists nihonjung && createdb nihonjung && uv run alembic upgrade head
	$(MAKE) seed-kana

seed-kana:
	uv run python -m scripts.seed_kana

reset-usage:
	uv run python -m scripts.reset_usage $(if $(EMAIL),--email $(EMAIL),)

ingest:
	uv run python -m scripts.ingest_material $(ARGS)

ingest-kanji:
	uv run python -m scripts.ingest_kanji_cards $(ARGS)

enrich-kanji:   ## fill missing kanji readings/meanings/examples via LLM (+Tavily) — doc 37
	uv run python -m scripts.enrich_kanji $(ARGS)

import-kanjivg:   ## seed kanji_strokes from KanjiVG for glyphs the hanzi-writer CDN lacks — doc 45
	uv run python -m scripts.import_kanjivg_strokes $(ARGS)

load-kanjidic:   ## fill kanji on/kun/meaning_en/strokes from KANJIDIC2 + translate meaning_id (LLM) — doc 21 §4
	uv run python -m scripts.load_kanjidic $(ARGS)

reprocess-failed:   ## re-run ingestion for status='failed' sources (LlamaParse credit etc.); use ARGS="--dry-run"
	uv run python -m scripts.reprocess_failed_sources $(ARGS)

verify:
	uv run python -m scripts.verify_qdrant

bucket:   ## create the GCS bucket for source files
	gcloud storage buckets create gs://nihonjung-materials --project=$(PROJECT) --location=$(REGION) --uniform-bucket-level-access 2>/dev/null || echo "bucket already exists"

gcs-cors:   ## allow the PWA origins to fetch bucket objects (translator history audio replay)
	gcloud storage buckets update gs://nihonjung-materials --cors-file=scripts/gcs-cors.json
	@echo "applied CORS from scripts/gcs-cors.json"

pubsub:   ## create the realtime-notifications Pub/Sub topic + DLQ (doc 35)
	scripts/setup_pubsub.sh

secret-push:   ## push the WHOLE .env as ONE Secret Manager secret (nihonjung-env)
	@test -f .env || (echo ".env not found" && exit 1)
	gcloud secrets create nihonjung-env --project=$(PROJECT) --data-file=.env 2>/dev/null \
	  || gcloud secrets versions add nihonjung-env --project=$(PROJECT) --data-file=.env
	@echo "pushed .env -> secret 'nihonjung-env' (mount in Cloud Run; set ENV_FILE to its path)"

lint:
	uv run ruff check .

fmt:
	uv run ruff format .
