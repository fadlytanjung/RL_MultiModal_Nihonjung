# backend/09 — Qdrant Collection & Client

> The vector store: collection design, payload schema + indexes, the `vector_repo` wrapper,
> and the **mandatory** ownership/visibility filter on every search (ADR-009). Implements the
> Qdrant side of the data architecture ([`04-data-architecture.md`](04-data-architecture.md));
> joined to Postgres by `source_id`.

---

## 1. Collection `nihonjung_materials`

| Property | Value | Why |
|----------|-------|-----|
| Vector size | `1536` (MRL dim of `gemini-embedding-001`) | accuracy/RAM balance; 768 fallback if free tier tight |
| Distance | `Cosine` | standard for normalized text embeddings |
| HNSW | `m=16`, `ef_construct=128` | good recall/build trade-off; `ef` tuned at query |
| Quantization | scalar `int8`, originals on disk | ~4× RAM cut → corpus fits free/small cluster |
| Payload indexes | `lesson`, `grammar_points`, `lang`, `content_type`, `owner_id`, `visibility`, `jlpt`, **`page`**, **`source_id`**, **`chunk_index`** | fast **pre-filtered** ANN + page-range scroll |

```python
# app/repositories/vector_repo.py  (bootstrap — idempotent, runs on startup/migrate)
from qdrant_client import AsyncQdrantClient, models as qm

async def ensure_collection(client: AsyncQdrantClient, name: str, dim: int) -> None:
    existing = {c.name for c in (await client.get_collections()).collections}
    if name not in existing:
        await client.create_collection(
            collection_name=name,
            vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE,
                                           on_disk=True),
            hnsw_config=qm.HnswConfigDiff(m=16, ef_construct=128),
            quantization_config=qm.ScalarQuantization(
                scalar=qm.ScalarQuantizationConfig(type=qm.ScalarType.INT8, always_ram=True)),
            optimizers_config=qm.OptimizersConfigDiff(default_segment_number=2),
        )
    # payload indexes (idempotent — create_payload_index is safe to re-issue)
    for field, schema in {
        "source_id": qm.PayloadSchemaType.KEYWORD,
        "owner_id": qm.PayloadSchemaType.KEYWORD,
        "visibility": qm.PayloadSchemaType.KEYWORD,
        "lang": qm.PayloadSchemaType.KEYWORD,
        "content_type": qm.PayloadSchemaType.KEYWORD,
        "grammar_points": qm.PayloadSchemaType.KEYWORD,
        "jlpt": qm.PayloadSchemaType.KEYWORD,
        "lesson": qm.PayloadSchemaType.INTEGER,
        "page": qm.PayloadSchemaType.INTEGER,           # page-range scroll (merge-back, doc 40)
        "section_path": qm.PayloadSchemaType.KEYWORD,   # reconstruct_section (ADR-014)
        "chunk_index": qm.PayloadSchemaType.INTEGER,    # ordered reconstruction
    }.items():
        await client.create_payload_index(name, field_name=field, field_schema=schema)
```

Local dev points at a containerized Qdrant (`QDRANT_URL=http://qdrant:6333`,
`QDRANT_API_KEY=""`); prod at Qdrant Cloud ([`27-containerization.md`](27-containerization.md) §5).

---

## 2. Point id & **mergeable** payload schema (ADR-014)

Each point is **self-contained**: it carries everything needed to filter, trace, ground,
**and reconstruct** larger passages from the vector store alone — no re-reading the source
file. This is the "merge chunks back" capability.

- **Point id** = deterministic **chunk hash** (UUIDv5 of `source_id + chunk_index +
  normalized_text`) → re-ingesting identical content upserts the same point (idempotent).
- **Order + links:** `chunk_index` (global doc order) + `prev_chunk_id`/`next_chunk_id`
  (doc-order linked list) + `section_path` (heading hierarchy) make neighbor and section
  reconstruction trivial.
- **Full content:** `md` holds the chunk's rich markdown (tables included), so a merged
  result is coherent without the original file.

```python
# app/schemas/vector.py
from pydantic import BaseModel, Field

PAYLOAD_SCHEMA_VERSION = 2   # bump when the payload shape changes (migration trigger)

class BBox(BaseModel):
    page: int
    x: float; y: float; w: float; h: float
    confidence: float | None = None

class ChunkPayload(BaseModel):
    # ── identity / tenancy / filtering ───────────────────────────────────────
    source_id: str
    owner_id: str
    visibility: str                       # shared|private  (mandatory filter, ADR-009)
    file_name: str
    file_hash: str
    lesson: int | None = None
    jlpt: str = "N4"
    grammar_points: list[str] = []
    content_type: str = "explanation"     # explanation|example|exercise|dialogue|table|heading
    lang: str = "ja"
    gloss_lang: list[str] = ["id", "en"]

    # ── content (self-contained for grounding + reconstruction) ──────────────
    text: str                             # plain text (embedded + grounding)
    md: str                               # rich markdown incl. tables (for merge-back)
    table_html: str | None = None         # when content_type == table
    table_csv: str | None = None

    # ── ordering / hierarchy / linkage (the "mergeable" core, ADR-014) ───────
    chunk_index: int                      # global order within the document
    section_path: list[str] = []          # ancestor heading titles, root→leaf
    block_ids: list[str] = []             # IR blocks composing this chunk (provenance)
    prev_chunk_id: str | None = None      # doc-order neighbors → expand/merge
    next_chunk_id: str | None = None
    char_start: int | None = None         # offset within the normalized doc text
    char_end: int | None = None
    page: int | None = None
    bbox: list[BBox] = []                 # union of source block boxes (highlight/trace)

    # ── provenance ───────────────────────────────────────────────────────────
    parser: str = "llamaparse"            # which ParserProvider produced the IR (ADR-013)
    parser_version: str | None = None
    schema_version: int = Field(default=PAYLOAD_SCHEMA_VERSION)
    ingested_at: str
```

Additional payload indexes for reconstruction queries (added in `ensure_collection` §1):
`chunk_index` (INTEGER), `section_path` (KEYWORD), `prev_chunk_id`/`next_chunk_id` (KEYWORD),
**`page` (INTEGER)** — required before page-filtered scroll (evidence backfill, merge-back by page).
`VectorRepo.ensure_payload_indexes()` is called before page-range scrolls.

---

## 3. The repo: upsert + the mandatory-filter search

```python
# app/repositories/vector_repo.py (continued)
import uuid
from qdrant_client import AsyncQdrantClient, models as qm
from app.schemas.vector import ChunkPayload

CHUNK_NS = uuid.UUID("7b9d2c14-0000-4000-8000-000000000001")  # fixed namespace

def chunk_point_id(source_id: str, idx: int, norm_text: str) -> str:
    return str(uuid.uuid5(CHUNK_NS, f"{source_id}:{idx}:{norm_text}"))

class VectorRepo:
    def __init__(self, client: AsyncQdrantClient, collection: str):
        self.c, self.col = client, collection

    async def upsert(self, points: list[tuple[str, list[float], ChunkPayload]]) -> None:
        await self.c.upsert(self.col, points=[
            qm.PointStruct(id=pid, vector=vec, payload=pl.model_dump())
            for pid, vec, pl in points
        ])

    async def delete_source(self, source_id: str) -> None:
        await self.c.delete(self.col, points_selector=qm.FilterSelector(
            filter=qm.Filter(must=[qm.FieldCondition(
                key="source_id", match=qm.MatchValue(value=source_id))])))

    async def search(self, vector: list[float], *, owner_id: str, top_k: int = 8,
                     lesson: int | None = None, grammar_point: str | None = None):
        # ADR-009: visibility/owner filter is NOT optional — built here, never by callers
        must = [qm.Filter(should=[
            qm.FieldCondition(key="visibility", match=qm.MatchValue(value="shared")),
            qm.FieldCondition(key="owner_id", match=qm.MatchValue(value=owner_id)),
        ])]
        if lesson is not None:
            must.append(qm.FieldCondition(key="lesson", match=qm.MatchValue(value=lesson)))
        if grammar_point:
            must.append(qm.FieldCondition(key="grammar_points", match=qm.MatchValue(value=grammar_point)))
        res = await self.c.query_points(
            self.col, query=vector, limit=top_k,
            query_filter=qm.Filter(must=must),
            with_payload=True,
            search_params=qm.SearchParams(hnsw_ef=128,
                quantization=qm.QuantizationSearchParams(rescore=True)),  # rescore int8 w/ originals
        )
        return res.points
```

- **`search()` always injects the visibility/owner filter** — there is no code path that
  searches without it. The RAG service ([`22-rag-retrieval-service.md`](22-rag-retrieval-service.md))
  calls this; it cannot opt out. A test asserts the filter is present.
- **`rescore=True`** uses on-disk originals to re-rank the int8 candidate set → recall stays
  high despite quantization.

---

## 3.5 Merge-back: reconstructing passages from the store (ADR-014)

Because every point carries full `md` + order + section + neighbor links, we rebuild
coherent passages **from Qdrant alone**. Three granularities:

```python
# app/repositories/vector_repo.py (continued)
    async def _scroll(self, must: list, *, order_key="chunk_index", limit=512):
        pts, _ = await self.c.scroll(self.col, scroll_filter=qm.Filter(must=must),
                                     with_payload=True, with_vectors=False, limit=limit)
        return sorted(pts, key=lambda p: p.payload.get(order_key, 0))

    async def expand_neighbors(self, point, *, radius: int = 1) -> str:
        """Merge a hit with ±radius doc-order neighbors → a coherent window."""
        ids, cur = [point.id], point
        for _ in range(radius):           # walk next links
            nxt = cur.payload.get("next_chunk_id")
            if not nxt: break
            ids.append(nxt); cur = (await self.c.retrieve(self.col, [nxt], with_payload=True))[0]
        cur = point
        for _ in range(radius):           # walk prev links
            prv = cur.payload.get("prev_chunk_id")
            if not prv: break
            ids.insert(0, prv); cur = (await self.c.retrieve(self.col, [prv], with_payload=True))[0]
        pts = await self.c.retrieve(self.col, ids, with_payload=True)
        return "\n\n".join(p.payload["md"] for p in sorted(pts, key=lambda p: p.payload["chunk_index"]))

    async def reconstruct_section(self, source_id: str, section_path: list[str]) -> str:
        """Full heading section, in order — from the store."""
        pts = await self._scroll([
            qm.FieldCondition(key="source_id", match=qm.MatchValue(value=source_id)),
            qm.FieldCondition(key="section_path", match=qm.MatchValue(value=section_path[-1])),
        ])
        return "\n\n".join(p.payload["md"] for p in pts)

    async def reconstruct_document(self, source_id: str) -> str:
        """Whole document, in order — resilient to losing the original parse."""
        pts = await self._scroll([qm.FieldCondition(key="source_id",
                                  match=qm.MatchValue(value=source_id))])
        return "\n\n".join(p.payload["md"] for p in pts)
```

| Granularity | Use |
|-------------|-----|
| `expand_neighbors(hit, radius)` | RAG: grow a precise hit to a readable window before grounding |
| `reconstruct_section(source_id, section_path)` | "show the whole grammar section this came from" |
| `reconstruct_document(source_id)` | re-export / re-chunk / audit a source without re-parsing |

The RAG retrieval service ([`22-rag-retrieval-service.md`](22-rag-retrieval-service.md)) uses
**hit + neighbor expansion** by default: search returns precise points (good ranking), then
each is expanded to its section window so the LLM sees complete context, not a truncated
fragment. This is the practical payoff of the mergeable schema.

---

## 4. Cross-lingual retrieval

The query is embedded with the **same** multilingual `gemini-embedding-001`
([`23-gemini-model-router-and-prompts.md`](23-gemini-model-router-and-prompts.md)), so an
Indonesian/English question retrieves the relevant **Japanese** chunk with no translation of
the corpus (data architecture §4). The repo is language-agnostic; only the embedding model
provides the cross-lingual bridge.

---

## 5. Consistency with Postgres

- `payload.source_id` ⇄ `sources.id` is the only cross-store key, **immutable** once written.
- **Re-ingest:** new `file_hash` → upsert new points (new chunk hashes) → `delete_source(old)`
  by filter → old PG rows soft-superseded. Order + idempotency make crash-replay safe
  ([`18-ingestion-overview-and-job.md`](18-ingestion-overview-and-job.md)).
- **Down store:** if Qdrant is unavailable, RAG returns `502 upstream_unavailable`; SRS/voice
  are unaffected (separate stores).

---

## 6. Scaling path
Free 1GB cluster (~250k vec @768d) → paid 2–4GB (no pausing, snapshots) → sharding/
replication on paid tiers (config flags, not re-architecture). Single collection, multi-tenant
by payload filter (ADR-009) — no per-user collections.

## 7. Open questions / to verify
- Validate real chunk count vs free-tier vector ceiling at `1536d`; fall back to `768d` MRL
  if needed (must match `QDRANT_VECTOR_DIM` + embed truncation).
- Tune `hnsw_ef` per recall target on a small labeled QA set ([`30-testing.md`](30-testing.md) eval).
- Confirm `query_points` vs legacy `search` API in the pinned `qdrant-client` version.

> Next: [`11-auth-service.md`](11-auth-service.md) (REST + auth) or jump to ingestion
> ([`18`](18-ingestion-overview-and-job.md)).
