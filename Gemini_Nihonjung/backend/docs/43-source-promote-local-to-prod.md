# backend/43 — Promote local ingest rows to prod (shared Qdrant)

> **Ops runbook** for keeping **prod Postgres** aligned with **local ingestion** when both
> environments share one **Qdrant collection** and one **GCS materials bucket**. Script:
> [`scripts/copy_source_to_prod.py`](../scripts/copy_source_to_prod.py).

---

## 1. Why this exists

```mermaid
flowchart LR
    subgraph local[Local dev]
        L1[Upload + ingest] --> L2[Postgres rows]
        L1 --> QD[(Qdrant shared)]
        L1 --> GCS[(GCS shared)]
    end
    subgraph prod[Prod API]
        P2[Postgres rows?]
        QD --> P2
        GCS --> P2
    end
    L2 -. copy script .-> P2
```

| Store | Shared? | What happens if prod Postgres is stale |
|-------|---------|----------------------------------------|
| **Qdrant** | Yes (same endpoint) | Vectors already exist — re-ingest wastes LlamaParse + embed |
| **GCS** | Yes (`nihonjung-materials`) | Files already at `sources.gcs_path` |
| **Postgres** | **No** (local vs prod DB) | Admin merge-back / evidence / chapter material preview break unless rows are copied |

**Copy relational ingest artifacts only.** Do **not** copy learning-content admin output — run
generate / publish / improve **on prod** ([`39`](39-content-generation-pipeline.md),
[`41`](41-content-review-and-improvement.md)).

---

## 2. Source graph (upload-once + parent)

Since doc 18 §7.3, a textbook PDF is **one staged original** plus **material children** (slices):

```
kind='original'  MODUL SHOKYUU 1 FULL.pdf     (GCS only, never ingested, chunk_count=0)
  ├── kind='material'  page 3–15   lesson=1   parent_source_id → original
  ├── kind='material'  page 16–26  lesson=2
  ├── …
  └── kind='material'  page 63–76  lesson=6
```

Standalone kanji cards (`Ame.png`, …) have **no parent** — each is its own `kind='material'` source.

**Prod got out of sync** when slices were ingested before the parent migration: same UUIDs and
Qdrant vectors, but `parent_source_id` / `lesson` NULL on prod. The script inserts **missing**
rows and optionally **`--sync-metadata`** to patch existing rows.

---

## 3. What the script copies

| Table | Scope |
|-------|--------|
| `raw_parses` | Parser JSON cache for each material slice |
| `sources` | Original + material rows (incl. `gcs_path`, `lesson`, `parent_source_id`, `kind`) |
| `kanji` | Glyphs linked via `kanji_sources` (insert-if-missing) |
| `kanji_sources` | Per-source kanji appearances |
| `vocab` | Compounds extracted from cards / materials |

**Never copied:** `chapters`, `exercises`, `generation_runs`, revisions, attempts, feedback,
`lesson_progress`, `audio_assets`, `examples`, …

All inserts: `ON CONFLICT DO NOTHING` (idempotent).

---

## 4. Commands

From `backend/`:

```bash
# 1) See drift (missing rows + metadata mismatches)
uv run python scripts/copy_source_to_prod.py --audit

# 2) Dry-run one material slice (includes parent original if set)
uv run python scripts/copy_source_to_prod.py --source-id <material-uuid>

# 3) Promote a whole textbook family (recommended after new slices locally)
uv run python scripts/copy_source_to_prod.py \
  --family --source-id <original-uuid> --sync-metadata --yes

# 4) Single new slice only
uv run python scripts/copy_source_to_prod.py --source-id <material-uuid> --yes
```

| Flag | Effect |
|------|--------|
| `--audit` | Read-only compare local (`.env`) vs prod (`.env.production`) |
| `--family` | `--source-id` must be `kind='original'`; copies original + all `status='ready'` children |
| `--sync-metadata` | After insert, `UPDATE` prod `kind`, `parent_source_id`, `lesson` from local for rows in the plan |
| `--yes` | Write to prod (default is dry-run) |

**Env files:** `DATABASE_URL` in `.env` (local) and `.env.production` (prod). Never commit secrets.

---

## 5. Typical workflow

1. **Ingest locally** (admin uploads → process slices → wait for `status='ready'`).
2. **Verify Qdrant** — vectors upserted (ingest log: `chunks=N`).
3. **`--audit`** — expect `missing_ready=0` for steady state; note `metadata_drift` for parent era.
4. **`--family --sync-metadata --yes`** on the staged original UUID when new Bab slices were added.
5. **On prod admin:** register / link `chapters.source_id`, **Generate**, **Publish** — do not copy exercises.

---

## 6. Preconditions & pitfalls

| Requirement | Why |
|-------------|-----|
| Same `owner_id` on copied rows | Qdrant payload filter (`visibility` + `owner_id`) |
| GCS object at `sources.gcs_path` | Prod signed URLs / re-ingest download |
| Prod migrations ≥ local schema | `kind`, `parent_source_id` columns exist (migration `0044_source_parent_kind`) |
| Do not re-ingest on prod for copied IDs | Would duplicate Qdrant work; use copy instead |

**Duplicate failed sources on prod:** e.g. an old failed slice with the same page range — safe to
delete on prod if a newer `ready` row exists locally with the canonical UUID.

**Lesson-only drift** on unrelated kanji cards (local Bab renumbering) — fix with a one-off
`--source-id` + `--sync-metadata` or manual `UPDATE`; not part of `--family`.

---

## 7. Acceptance checklist

After promote:

- [ ] `--audit` shows `missing_ready=0` for the slices you care about
- [ ] Prod `GET /admin/chapters/{id}/material` returns markdown for linked `source_id`
- [ ] Prod evidence / backfill resolves Qdrant chunk IDs (not `page-N` only)
- [ ] Exercises / generation runs created **on prod** only

---

## 8. Reverse: prod → local (`scripts/sync-prod-to-local.sh`)

Sometimes the drift runs the other way — content was ingested/generated against **prod** and the
**local** DB is missing the rows (e.g. a fresh clone, or chapters generated on prod). Re-ingesting
locally would re-spend LlamaParse / Landing-AI credits to recreate vectors that already live in the
shared Qdrant, so instead we copy the rows **down** from prod with
[`scripts/sync-prod-to-local.sh`](../../scripts/sync-prod-to-local.sh) (repo root).

| Property | How |
|----------|-----|
| **Version-safe** | Uses `psql \copy` (server-side COPY), not `pg_dump` — `pg_dump` refuses to dump from a server newer than itself (local pg16 vs prod pg17). Connects to Supabase's **session pooler** (`:5432`), not the transaction pooler (`:6543`). |
| **FK-safe** | Loads under `session_replication_role = replica` so audit columns referencing prod-only users (`generation_runs.requested_by`, `exercise_revisions.proposed_by`) don't trip FK errors. Requires the LOCAL role to be superuser. |
| **Dry-run default** | Stages in a transaction and **rolls back**, printing rows that would change. `--apply` commits. |

**Two strategies (the exercise bank has independent UUIDs per env, so PK insert alone would duplicate/orphan):**

| Table group | Behaviour |
|-------------|-----------|
| Shared content — `sources`, `raw_parses`, `kanji`, `kanji_strokes`, `kanji_sources`, `vocab`, `audio_assets` | Always additive `ON CONFLICT DO NOTHING` (stable keys). Local-only rows survive. |
| Exercise bank — `chapters`, `generation_runs`, `exercises`, `exercise_revisions`, `examples` | `--mode fill` (default): add only chapters local is missing (by `level,chapter_no`) + their exercises; local chapters/attempts/progress untouched. `--mode mirror`: clear the local bank (cascades local `exercise_attempts`/`exercise_feedback`/`lesson_progress` + chapter-linked `study_sessions`) and reload prod verbatim — local bank becomes **identical to prod**, local progress is reset. |

```bash
scripts/sync-prod-to-local.sh                       # dry-run, fill
scripts/sync-prod-to-local.sh --apply               # fill missing chapters/content
scripts/sync-prod-to-local.sh --mode mirror --apply # make local bank == prod (destructive)
```

`owner_id` is the same seeded constant in both envs (`00000000-0000-7000-8000-000000000001`), so
copied `sources` keep a valid shared-Qdrant `visibility`/`owner_id` filter. **Never** copy `users`.

---

## 9. Related docs

- Upload + slice model: [`18-ingestion-overview-and-job.md`](18-ingestion-overview-and-job.md) §7
- Merge-back reads: [`40-content-merge-back-and-chapter-read.md`](40-content-merge-back-and-chapter-read.md)
- Content generation (prod-only): [`39-content-generation-pipeline.md`](39-content-generation-pipeline.md)
