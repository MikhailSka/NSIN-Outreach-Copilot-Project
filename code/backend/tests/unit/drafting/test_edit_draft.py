"""Unit tests for the EditDraft use-case (FR-15 draft edit).

All tests use ``InMemoryDraftRepository`` (implements ``DraftRepository`` without
I/O). EditDraft loads the conversation's current draft, records the user's inline
edit (``edited_body`` + ``edited_by_user=True``), persists it via ``update`` and
returns it. The original generated ``body`` is kept untouched (FR-15: editing the
draft does not lose the original generated version).

Scenarios:
1. Happy path — sets ``edited_body`` and ``edited_by_user=True`` on the current draft.
2. The original ``body`` is preserved (only ``edited_body`` changes).
3. The change is persisted (a subsequent ``get_current`` reflects the edit).
4. No current draft → ``NotFoundError``; nothing stored.
"""

from uuid import uuid4

import pytest

# Production module — does NOT exist yet (RED phase).
from features.drafting.application.use_cases.edit_draft import EditDraft
from features.drafting.domain.models import Draft
from shared.errors import AppError, NotFoundError
from tests.fakes.drafting_fakes import InMemoryDraftRepository

pytestmark = pytest.mark.asyncio

_CONV_ID = uuid4()


async def _seed_current_draft(
    repo: InMemoryDraftRepository,
    *,
    body: str = "Original generated body.",
) -> Draft:
    """Persist a single current draft and return the stored domain object."""
    return await repo.add(
        Draft(
            conversation_id=_CONV_ID,
            body=body,
            is_current=True,
            edited_by_user=False,
        )
    )


# ---------------------------------------------------------------------------
# 1-3. Happy path
# ---------------------------------------------------------------------------


class TestEditDraftHappyPath:
    async def test_returns_draft_domain_object(self) -> None:
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo)
        uc = EditDraft(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID, edited_body="My edited reply."
        )
        assert isinstance(result, Draft)

    async def test_sets_edited_body(self) -> None:
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo)
        uc = EditDraft(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID, edited_body="My edited reply."
        )
        assert result.edited_body == "My edited reply."

    async def test_sets_edited_by_user_true(self) -> None:
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo)
        uc = EditDraft(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID, edited_body="Edited."
        )
        assert result.edited_by_user is True

    async def test_original_body_preserved(self) -> None:
        """FR-15: the original generated body is kept for reference."""
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo, body="Original generated body.")
        uc = EditDraft(repo)
        result = await uc.execute(
            conversation_id=_CONV_ID, edited_body="Totally different text."
        )
        assert result.body == "Original generated body."

    async def test_edit_is_persisted(self) -> None:
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo)
        uc = EditDraft(repo)
        await uc.execute(conversation_id=_CONV_ID, edited_body="Persisted edit.")
        stored = await repo.get_current(_CONV_ID)
        assert stored is not None
        assert stored.edited_body == "Persisted edit."
        assert stored.edited_by_user is True

    async def test_keeps_same_draft_id(self) -> None:
        """Editing updates the current draft in place — no new draft is created."""
        repo = InMemoryDraftRepository()
        seeded = await _seed_current_draft(repo)
        uc = EditDraft(repo)
        result = await uc.execute(conversation_id=_CONV_ID, edited_body="Edit.")
        assert result.id == seeded.id
        assert repo.count() == 1

    async def test_stays_current(self) -> None:
        repo = InMemoryDraftRepository()
        await _seed_current_draft(repo)
        uc = EditDraft(repo)
        result = await uc.execute(conversation_id=_CONV_ID, edited_body="Edit.")
        assert result.is_current is True


# ---------------------------------------------------------------------------
# 4. No current draft → NotFoundError
# ---------------------------------------------------------------------------


class TestEditDraftNotFound:
    async def test_raises_not_found_when_no_current_draft(self) -> None:
        repo = InMemoryDraftRepository()
        uc = EditDraft(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(conversation_id=_CONV_ID, edited_body="Edit.")

    async def test_not_found_is_app_error(self) -> None:
        repo = InMemoryDraftRepository()
        uc = EditDraft(repo)
        with pytest.raises(AppError):
            await uc.execute(conversation_id=uuid4(), edited_body="Edit.")

    async def test_nothing_stored_when_no_current_draft(self) -> None:
        repo = InMemoryDraftRepository()
        uc = EditDraft(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(conversation_id=_CONV_ID, edited_body="Edit.")
        assert repo.count() == 0
