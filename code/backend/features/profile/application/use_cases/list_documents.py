"""ListDocuments use case (FR-01 / RW-3).

Returns every stored grounding document (newest first). Depends only on the
outbound port — no SQLAlchemy, no FastAPI.
"""

from features.profile.application.ports.outbound import ProfileRepository
from features.profile.domain.models import Profile


class ListDocuments:
    """List all uploaded grounding documents (RW-3)."""

    def __init__(self, documents: ProfileRepository) -> None:
        self._documents = documents

    async def execute(self) -> list[Profile]:
        return await self._documents.list()
