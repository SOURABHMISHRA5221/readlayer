"""Pre-extract recheck key points for demo articles on staging (integrator step, finals w3-recheck).

  FIRESTORE_DATABASE=finals GROUNDING_CHECK_ENABLED=true MODEL_QUALITY=vertex_ai/gemini-3.8-flash \
    uv run python -m evals.recheck.warm <content_id> [<content_id> ...]

A first recheck on a cold article runs extraction + Check Grounding + the comparison (can be
30 s+). This fills the shared `recheck_points` cache in the finals database so the demo's first
check only pays for the comparison. About $0.006 per article. Refuses any database but finals.
The cache key depends on the article text, the points prompt version and GROUNDING_CHECK_ENABLED
(the grounding rule), so set GROUNDING_CHECK_ENABLED as the staging service has it. MODEL_QUALITY
only picks the model that extracts; it is not part of the key.
"""

import asyncio
import os
import sys


async def main(ids: list[str]) -> None:
    from app.recheck import service
    from app.store.content_repo import get_content_store
    from app.store.docstore import get_doc_store

    for cid in ids:
        doc = await get_content_store().get(cid)
        if doc is None:
            print(f"{cid}: not found")
            continue
        try:
            key, points = await service.key_points(doc, get_doc_store())
            if await service.is_cached(doc, get_doc_store()):
                print(f"{cid}: {len(points)} key points cached ({key[:10]})")
            else:
                print(f"{cid}: {len(points)} key points served, NOT cached (grounding unavailable)"
                      " - run again")  # fmt: skip
        except service.NoKeyPoints:
            print(f"{cid}: no recheck for this article (fewer than 3 grounded key points)")


if __name__ == "__main__":
    if os.environ.get("FIRESTORE_DATABASE") != "finals":
        sys.exit("refusing to run: set FIRESTORE_DATABASE=finals")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1:]))
