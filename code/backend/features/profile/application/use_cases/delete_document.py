"""DeleteDocument use case (FR-01 / RW-3).

Removes one grounding document by id. The repository raises
:class:`~shared.errors.NotFoundError` when the id is unknown (the HTTP boundary
maps it to 404). Depends only on the outbound port — no SQLAlchemy, no FastAPI.
"""

from uuid import UUID

from features.profile.application.ports.outbound import ProfileRepository


class DeleteDocument:
    """Delete one uploaded grounding document (RW-3)."""

    def __init__(self, documents: ProfileRepository) -> None:
        self._documents = documents

    async def execute(self, document_id: UUID) -> None:
        await self._documents.delete(document_id)
