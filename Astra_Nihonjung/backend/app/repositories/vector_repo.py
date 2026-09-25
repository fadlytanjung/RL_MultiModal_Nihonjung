"""Qdrant access. Indexes + upsert + filtered search are defined against **our** ChunkPayload
schema ([`schemas/vector.py`]) — not any parser's shape."""
import logging

from qdrant_client import AsyncQdrantClient, models as qm

from app.schemas.vector import ChunkPayload

log = logging.getLogger(__name__)

# Per-collection payload indexes are created once per process (idempotent in Qdrant, but each
# create_payload_index call still hits the network — avoid 9× PUT on every evidence scroll).
_INDEXED_COLLECTIONS: set[str] = set()

# payload fields we filter / reconstruct on (subset of ChunkPayload)
_INDEXES = {
    "source_id": qm.PayloadSchemaType.KEYWORD,
    "owner_id": qm.PayloadSchemaType.KEYWORD,
    "visibility": qm.PayloadSchemaType.KEYWORD,
    "lesson": qm.PayloadSchemaType.INTEGER,
    "page": qm.PayloadSchemaType.INTEGER,
    "content_type": qm.PayloadSchemaType.KEYWORD,
    "lang": qm.PayloadSchemaType.KEYWORD,
    "section_path": qm.PayloadSchemaType.KEYWORD,
    "chunk_index": qm.PayloadSchemaType.INTEGER,
}


class VectorRepo:
    def __init__(self, url: str, api_key: str, collection: str, dim: int):
        self.client = AsyncQdrantClient(url=url, api_key=api_key, timeout=60)
        self.collection = collection
        self.dim = dim

    async def ensure_collection(self) -> None:
        names = {c.name for c in (await self.client.get_collections()).collections}
        if self.collection not in names:
            await self.client.create_collection(
                self.collection,
                vectors_config=qm.VectorParams(size=self.dim, distance=qm.Distance.COSINE),
            )
            log.info("created qdrant collection %s (dim=%d)", self.collection, self.dim)
        await self.ensure_payload_indexes()

    async def ensure_payload_indexes(self) -> None:
        """Idempotent payload indexes — required before filtering scroll on ``page``, etc."""
        if self.collection in _INDEXED_COLLECTIONS:
            return
        for field, schema in _INDEXES.items():
            try:
                await self.client.create_payload_index(
                    self.collection, field_name=field, field_schema=schema,
                )
            except Exception:  # noqa: BLE001 — already exists / race
                pass
        _INDEXED_COLLECTIONS.add(self.collection)

    async def upsert(self, points: list[tuple[str, list[float], ChunkPayload]]) -> None:
        await self.client.upsert(self.collection, points=[
            qm.PointStruct(id=pid, vector=vec, payload=pl.model_dump()) for pid, vec, pl in points
        ])

    async def delete_source(self, source_id: str) -> None:
        await self.client.delete(self.collection, points_selector=qm.FilterSelector(
            filter=qm.Filter(must=[qm.FieldCondition(key="source_id", match=qm.MatchValue(value=source_id))])
        ))

    async def search(self, vector: list[float], *, owner_id: str, top_k: int = 8,
                     lesson: int | None = None, lang: str | None = None) -> list[dict]:
        must: list = [qm.Filter(should=[  # tenant isolation is mandatory (ADR-009)
            qm.FieldCondition(key="visibility", match=qm.MatchValue(value="shared")),
            qm.FieldCondition(key="owner_id", match=qm.MatchValue(value=owner_id)),
        ])]
        if lesson:  # 0 / None == no lesson filter
            must.append(qm.FieldCondition(key="lesson", match=qm.MatchValue(value=lesson)))
        if lang:  # filter to the UI language (id / en); None == any language
            must.append(qm.FieldCondition(key="lang", match=qm.MatchValue(value=lang)))
        res = await self.client.query_points(
            self.collection, query=vector, limit=top_k,
            query_filter=qm.Filter(must=must), with_payload=True,
        )
        return [{"id": str(p.id), "score": p.score, "payload": p.payload} for p in res.points]

    async def scroll_chunks(
        self,
        *,
        owner_id: str,
        source_id: str | None = None,
        lesson: int | None = None,
        lang: str | None = None,
        page_from: int | None = None,
        page_to: int | None = None,
        batch: int = 256,
    ) -> list[dict]:
        """Read back ALL chunks matching the filter (no vector — `scroll`, not `search`) so callers
        can merge them into a full page/chapter markdown (ADR-014, doc 40). Tenant isolation is
        mandatory (ADR-009): only `shared` or the caller's own private chunks."""
        must: list = [qm.Filter(should=[
            qm.FieldCondition(key="visibility", match=qm.MatchValue(value="shared")),
            qm.FieldCondition(key="owner_id", match=qm.MatchValue(value=owner_id)),
        ])]
        if source_id:
            must.append(qm.FieldCondition(key="source_id", match=qm.MatchValue(value=source_id)))
        if lesson is not None:
            must.append(qm.FieldCondition(key="lesson", match=qm.MatchValue(value=lesson)))
        if lang:
            must.append(qm.FieldCondition(key="lang", match=qm.MatchValue(value=lang)))
        if page_from is not None or page_to is not None:
            await self.ensure_payload_indexes()
            must.append(qm.FieldCondition(
                key="page", range=qm.Range(gte=page_from, lte=page_to)
            ))
        flt = qm.Filter(must=must)
        out: list[dict] = []
        offset = None
        while True:
            points, offset = await self.client.scroll(
                self.collection, scroll_filter=flt, with_payload=True,
                limit=batch, offset=offset,
            )
            out.extend({"id": str(p.id), "payload": p.payload} for p in points)
            if offset is None:
                break
        return out

    async def set_source_payload(self, source_id: str, payload: dict) -> int:
        """Set/overwrite payload fields (e.g. `lesson`, `jlpt`) on ALL points of a source — backfill
        metadata that was missing at ingest, keyed by the stable `source_id`. Returns points affected."""
        flt = qm.Filter(
            must=[qm.FieldCondition(key="source_id", match=qm.MatchValue(value=source_id))]
        )
        await self.client.set_payload(self.collection, payload=payload, points=flt, wait=True)
        res = await self.client.count(self.collection, count_filter=flt, exact=True)
        return int(res.count)

    async def count(self) -> int:
        return (await self.client.count(self.collection, exact=True)).count

    async def retrieve_by_ids(self, ids: list[str]) -> list[dict]:
        """Point lookups by Qdrant id — used for exercise evidence review (doc 41)."""
        if not ids:
            return []
        res = await self.client.retrieve(
            collection_name=self.collection, ids=ids, with_payload=True,
        )
        return [{"id": str(p.id), "payload": p.payload} for p in res]

    async def close(self) -> None:
        await self.client.close()
