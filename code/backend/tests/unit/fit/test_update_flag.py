"""Unit tests for the UpdateFlag use-case (FR-08).

Production module under test — does NOT exist yet (RED phase):
    features.fit.application.use_cases.update_flag.UpdateFlag

Scenarios:
- Dismissing a flag sets dismissed=True.
- Setting a user_note is persisted.
- Only supplied fields are changed; other fields are preserved.
- NotFoundError is raised when the flag_id does not exist.
- Updating a flag that already has a note preserves the update.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from features.fit.application.use_cases.update_flag import UpdateFlag
from features.fit.domain.models import Flag
from shared.db.enums import FlagSeverity, FlagType, FlagVerdict
from shared.errors import NotFoundError
from tests.fakes.fit_fakes import InMemoryFlagRepository

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()


def _make_flag(**overrides: object) -> Flag:
    defaults: dict = {
        "conversation_id": CONV_ID,
        "type": FlagType.goal_fit,
        "target": "Solution Architect",
        "message": "Role matches your target.",
        "severity": FlagSeverity.info,
        "verdict": FlagVerdict.on_target,
        "user_note": None,
        "dismissed": False,
        "id": uuid4(),
        "created_at": datetime.now(UTC),
    }
    defaults.update(overrides)
    return Flag(**defaults)


async def _seed(repo: InMemoryFlagRepository, **overrides: object) -> Flag:
    flag = _make_flag(**overrides)
    # Directly insert the flag into the fake (already has an id/created_at).
    repo._records.append(flag)
    return flag


def _make_uc(repo: InMemoryFlagRepository) -> UpdateFlag:
    return UpdateFlag(flags=repo)


# ---------------------------------------------------------------------------
# Dismiss flag
# ---------------------------------------------------------------------------


class TestUpdateFlagDismiss:
    async def test_dismiss_sets_dismissed_true(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=False)
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, dismissed=True)  # type: ignore[arg-type]
        assert result.dismissed is True

    async def test_dismiss_false_clears_dismissed(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=True)
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, dismissed=False)  # type: ignore[arg-type]
        assert result.dismissed is False

    async def test_dismiss_persisted_in_repository(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=False)
        uc = _make_uc(repo)
        await uc.execute(flag_id=flag.id, dismissed=True)  # type: ignore[arg-type]
        stored = await repo.get(flag.id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.dismissed is True

    async def test_dismiss_preserves_other_fields(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=False, user_note="existing note")
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, dismissed=True)  # type: ignore[arg-type]
        assert result.user_note == "existing note"


# ---------------------------------------------------------------------------
# Set user_note
# ---------------------------------------------------------------------------


class TestUpdateFlagUserNote:
    async def test_user_note_is_set(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, user_note=None)
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, user_note="I have Kubernetes certs")  # type: ignore[arg-type]
        assert result.user_note == "I have Kubernetes certs"

    async def test_user_note_persisted_in_repository(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, user_note=None)
        uc = _make_uc(repo)
        await uc.execute(flag_id=flag.id, user_note="note text")  # type: ignore[arg-type]
        stored = await repo.get(flag.id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.user_note == "note text"

    async def test_user_note_preserves_dismissed_state(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=True, user_note=None)
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, user_note="Addressed already")  # type: ignore[arg-type]
        assert result.dismissed is True

    async def test_user_note_can_be_cleared_to_none(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, user_note="old note")
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id, user_note=None)  # type: ignore[arg-type]
        assert result.user_note is None


# ---------------------------------------------------------------------------
# Combined update
# ---------------------------------------------------------------------------


class TestUpdateFlagCombined:
    async def test_dismiss_and_note_together(self) -> None:
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=False, user_note=None)
        uc = _make_uc(repo)
        result = await uc.execute(
            flag_id=flag.id,  # type: ignore[arg-type]
            dismissed=True,
            user_note="Handled",
        )
        assert result.dismissed is True
        assert result.user_note == "Handled"

    async def test_no_fields_provided_returns_flag_unchanged(self) -> None:
        """Calling execute with no optional fields must not alter the flag."""
        repo = InMemoryFlagRepository()
        flag = await _seed(repo, dismissed=False, user_note="original")
        uc = _make_uc(repo)
        result = await uc.execute(flag_id=flag.id)  # type: ignore[arg-type]
        assert result.dismissed is False
        assert result.user_note == "original"


# ---------------------------------------------------------------------------
# NotFoundError
# ---------------------------------------------------------------------------


class TestUpdateFlagNotFound:
    async def test_raises_not_found_when_flag_missing(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(flag_id=uuid4(), dismissed=True)

    async def test_raises_not_found_for_wrong_flag_id(self) -> None:
        repo = InMemoryFlagRepository()
        await _seed(repo)
        uc = _make_uc(repo)
        with pytest.raises(NotFoundError):
            await uc.execute(flag_id=uuid4())  # different ID
