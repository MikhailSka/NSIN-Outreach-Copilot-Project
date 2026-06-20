"""Unit tests for the SaveGoals use case (FR-01).

All dependencies are replaced with in-memory fakes. Tests cover:
- Saving goals with a target role stores them.
- Empty target_roles is allowed (FR-01 says warn, not reject).
- Second save updates the same record (upsert), id is preserved.
- All optional fields are persisted correctly.
"""

import pytest

from features.profile.application.use_cases.save_goals import SaveGoals
from features.profile.domain.models import Goals
from tests.fakes.profile_fakes import InMemoryGoalsRepository


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_use_case() -> tuple[SaveGoals, InMemoryGoalsRepository]:
    repo = InMemoryGoalsRepository()
    uc = SaveGoals(goals=repo)
    return uc, repo


async def _save(uc: SaveGoals, **overrides: object) -> Goals:
    defaults: dict[str, object] = dict(
        target_roles=[],
        avoid_roles=[],
        priorities=[],
        deal_breakers=[],
        allow_strategic_exceptions=True,
        notes=None,
    )
    defaults.update(overrides)
    return await uc.execute(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Happy path — save with content
# ---------------------------------------------------------------------------


class TestSaveGoalsHappyPath:
    async def test_returns_goals_domain_object(self) -> None:
        uc, _ = _make_use_case()
        result = await _save(uc, target_roles=["Solution Architect"])
        assert isinstance(result, Goals)

    async def test_target_roles_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["Solution Architect", "Cloud Architect"])
        stored = await repo.get()
        assert stored is not None
        assert stored.target_roles == ["Solution Architect", "Cloud Architect"]

    async def test_avoid_roles_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], avoid_roles=["Support Engineer"])
        stored = await repo.get()
        assert stored is not None
        assert stored.avoid_roles == ["Support Engineer"]

    async def test_priorities_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], priorities=["remote", "comp"])
        stored = await repo.get()
        assert stored is not None
        assert stored.priorities == ["remote", "comp"]

    async def test_deal_breakers_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], deal_breakers=["relocation"])
        stored = await repo.get()
        assert stored is not None
        assert stored.deal_breakers == ["relocation"]

    async def test_allow_strategic_exceptions_false(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], allow_strategic_exceptions=False)
        stored = await repo.get()
        assert stored is not None
        assert stored.allow_strategic_exceptions is False

    async def test_notes_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], notes="Looking for Warsaw-based roles")
        stored = await repo.get()
        assert stored is not None
        assert stored.notes == "Looking for Warsaw-based roles"

    async def test_returned_goals_have_server_assigned_id(self) -> None:
        uc, _ = _make_use_case()
        result = await _save(uc, target_roles=["SA"])
        assert result.id is not None


# ---------------------------------------------------------------------------
# Empty target_roles allowed
# ---------------------------------------------------------------------------


class TestSaveGoalsEmptyTargetRoles:
    async def test_empty_target_roles_does_not_raise(self) -> None:
        uc, _ = _make_use_case()
        # Should complete without any exception.
        result = await _save(uc, target_roles=[])
        assert isinstance(result, Goals)

    async def test_empty_target_roles_persisted(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=[])
        stored = await repo.get()
        assert stored is not None
        assert stored.target_roles == []


# ---------------------------------------------------------------------------
# Upsert semantics — second save updates, does not duplicate
# ---------------------------------------------------------------------------


class TestSaveGoalsUpsert:
    async def test_second_save_preserves_id(self) -> None:
        uc, repo = _make_use_case()
        first = await _save(uc, target_roles=["SA"])
        second = await _save(uc, target_roles=["Cloud Architect"])
        assert second.id == first.id

    async def test_second_save_updates_target_roles(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"])
        await _save(uc, target_roles=["Cloud Architect"])
        stored = await repo.get()
        assert stored is not None
        assert stored.target_roles == ["Cloud Architect"]

    async def test_only_one_goals_record_after_multiple_saves(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"])
        await _save(uc, target_roles=["TA"])
        await _save(uc, target_roles=["PM"])
        # InMemoryGoalsRepository has a single slot; get() returns just one.
        stored = await repo.get()
        assert stored is not None
        assert stored.target_roles == ["PM"]

    async def test_third_save_still_same_id(self) -> None:
        uc, repo = _make_use_case()
        first = await _save(uc, target_roles=["SA"])
        await _save(uc, target_roles=["TA"])
        third = await _save(uc, target_roles=["PM"])
        assert third.id == first.id

    async def test_second_save_different_field_updates_correctly(self) -> None:
        uc, repo = _make_use_case()
        await _save(uc, target_roles=["SA"], notes="first note")
        await _save(uc, target_roles=["SA"], notes="updated note")
        stored = await repo.get()
        assert stored is not None
        assert stored.notes == "updated note"
