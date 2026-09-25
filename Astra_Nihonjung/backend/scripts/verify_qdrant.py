"""Validate ingested vectors directly against Qdrant Cloud.

Usage: python -m scripts.verify_qdrant
"""
import asyncio

from app.core.config import get_settings
from qdrant_client import AsyncQdrantClient


async def main() -> None:
    s = get_settings()
    client = AsyncQdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key, timeout=60)
    cols = [c.name for c in (await client.get_collections()).collections]
    print("collections:", cols)
    if s.qdrant_collection not in cols:
        print(f"collection {s.qdrant_collection} not found")
        return

    info = await client.get_collection(s.qdrant_collection)
    print(f"\ncollection '{s.qdrant_collection}':")
    print(f"  points_count = {info.points_count}")
    print(f"  vector size  = {info.config.params.vectors.size}")

    pts, _ = await client.scroll(s.qdrant_collection, limit=5, with_payload=True, with_vectors=False)
    print(f"\nsample points ({len(pts)}):")
    for p in pts:
        pl = p.payload or {}
        print(f"  id={str(p.id)[:8]} src={str(pl.get('source_id'))[:8]} "
              f"file={pl.get('file_name')} p{pl.get('page')} "
              f"sec={pl.get('section_path')} :: {str(pl.get('text'))[:60]!r}")
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
