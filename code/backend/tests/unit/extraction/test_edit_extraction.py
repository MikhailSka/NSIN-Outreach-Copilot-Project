"""Unit tests for the EditExtraction use-case (FR-05).

Scenarios:
- Partial field updates are applied; other fields stay unchanged.
- ``edited_by_user`` is always set to True after any edit.
- ``NotFoundError`` is raised when no extraction exists for the conversation.
- Only the fields that are explicitly passed are changed (no side-effects on
  unrelated fields).
"""

from uuid import uuid4

import pytest

from features.extraction.application.use_cases.edit_extraction import EditExtraction
from features.extraction.domain.models import Extraction
from shared.db.enums import RemoteMode, Seniority
from shared.errors import NotFoundError
from tests.fakes.extraction_fakes import InMemoryExtractionRepository

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CONV_ID = uuid4()


async def _seed(
    repo: InMemoryExtractionRepository,
    **overrides: object,
) -> Extraction:
    """Persist a minimal extraction and return it."""
    defaults: dict = {
        "conversation_id": _CONV_ID,
        "source_message_id": None,
        "role_title": "Original Title",
        "summary": "Original summary.",
        "edited_by_user": False,
        "seniority": Seniority.mid,
        "remote": RemoteMode.onsite,
        "tech_stack": ["Go"],
    }
    defaults.update(overrides)
    extraction = Extraction(**defaults)
    return await repo.upsert(extraction)


def _make_uc(repo: InMemoryExtractionRepository) -> EditExtraction:
    return EditExtraction(extractions=repo)


# ---------------------------------------------------------------------------
# Partial updates apply
# ---------------------------------------------------------------------------


class TestEditExtractionAppliesFields:
    async def test_role_title_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            role_title="New Title",
        )
        assert result.role_title == "New Title"

    async def test_summary_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            summary="Updated summary.",
        )
        assert result.summary == "Updated summary."

    async def test_compensation_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            compensation="28 000 PLN/month",
        )
        assert result.compensation == "28 000 PLN/month"

    async def test_seniority_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            seniority=Seniority.lead,
        )
        assert result.seniority is Seniority.lead

    async def test_tech_stack_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            tech_stack=["Rust", "gRPC"],
        )
        assert result.tech_stack == ["Rust", "gRPC"]

    async def test_remote_is_updated(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            remote=RemoteMode.remote,
        )
        assert result.remote is RemoteMode.remote


# ---------------------------------------------------------------------------
# Unrelated fields are preserved (partial update)
# ---------------------------------------------------------------------------


class TestEditExtractionPreservesOtherFields:
    async def test_unmodified_role_title_preserved_when_updating_summary(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo, role_title="Preserved Title")
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            summary="Changed summary.",
        )
        assert result.role_title == "Preserved Title"

    async def test_seniority_preserved_when_updating_compensation(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo, seniority=Seniority.senior)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            compensation="35k",
        )
        assert result.seniority is Seniority.senior

    async def test_tech_stack_preserved_when_updating_role_title(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo, tech_stack=["Elixir", "Phoenix"])
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            role_title="Different Title",
        )
        assert result.tech_stack == ["Elixir", "Phoenix"]


# ---------------------------------------------------------------------------
# edited_by_user always set to True
# ---------------------------------------------------------------------------


class TestEditExtractionSetsEditedByUser:
    async def test_edited_by_user_is_true_after_edit(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo, edited_by_user=False)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            role_title="Any change",
        )
        assert result.edited_by_user is True

    async def test_edited_by_user_stays_true_on_second_edit(self) -> None:
        """Editing an already-edited extraction keeps edited_by_user=True."""
        repo = InMemoryExtractionRepository()
        await _seed(repo, edited_by_user=True)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            summary="Second edit.",
        )
        assert result.edited_by_user is True

    async def test_result_is_persisted_in_repo(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID,
            summary="Persisted edit.",
        )
        stored = await repo.get_by_conversation(_CONV_ID)
        assert stored is not None
        assert stored.id == result.id
        assert stored.edited_by_user is True


# ---------------------------------------------------------------------------
# NotFoundError when no extraction exists
# ---------------------------------------------------------------------------


class TestEditExtractionNotFound:
    async def test_raises_not_found_when_no_extraction_exists(self) -> None:
        repo = InMemoryExtractionRepository()
        uc = _make_uc(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(
                conversation_id=uuid4(),
                role_title="Anything",
            )

    async def test_raises_not_found_for_wrong_conversation_id(self) -> None:
        repo = InMemoryExtractionRepository()
        await _seed(repo)  # seeded for _CONV_ID
        uc = _make_uc(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(
                conversation_id=uuid4(),  # different id
                role_title="Ghost",
            )
