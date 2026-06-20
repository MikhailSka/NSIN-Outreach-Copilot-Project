"""Backfill conversation stages (FR-10) for already-imported threads.

Run once inside the ``api`` container against the configured ``DATABASE_URL``::

    docker compose run --rm api python -m scripts.backfill_stages
    # ...or against the already-running stack:
    docker exec code-api-1 python -m scripts.backfill_stages

Why this exists: stage classification (:class:`ClassifyStage`) was added to the
per-message pipeline, so newly ingested or re-analyzed conversations now get a real
stage. Every conversation imported BEFORE that change is still parked at the ``new``
default. This script reads each OPEN conversation's thread once and advances it to the
stage its messages support — using the SAME monotonic rule the pipeline uses (only ever
forward, never reopening a ``closed`` one), so it is safe to re-run: an already-correct
stage is a no-op and writes nothing.

The LLM provider is the dashboard-selected one resolved from the settings row, exactly
as the background pipeline resolves it. One LLM call per open conversation.
"""

import asyncio

from app.composition import (
    make_classify_stage,
    make_conversation_repository,
    resolve_llm_provider_from_session,
)
from shared.db.engine import get_sessionmaker


async def backfill_stages() -> None:
    """Reclassify every OPEN conversation's stage in one session/transaction."""
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        llm = await resolve_llm_provider_from_session(session)
        classify = make_classify_stage(session, llm)
        conversations = await make_conversation_repository(session).list_open()
        print(f"Reclassifying {len(conversations)} open conversation(s)...")

        advanced = 0
        for conversation in conversations:
            if conversation.id is None:
                continue
            before = conversation.stage
            after = await classify.execute(conversation_id=conversation.id)
            if after is not None and after is not before:
                advanced += 1
                label = conversation.hiring_company or "(unknown company)"
                print(f"  {label}: {before} -> {after}")

        await session.commit()
        print(f"Done. Advanced {advanced} of {len(conversations)} conversation(s).")


if __name__ == "__main__":
    asyncio.run(backfill_stages())
