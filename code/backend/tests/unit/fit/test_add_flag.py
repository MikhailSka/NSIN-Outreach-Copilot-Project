"""Unit tests for the AddManualFlag use-case (RW-1, user-added flags).

Production module under test — does NOT exist yet (RED phase):
    features.fit.application.use_cases.add_flag.AddManualFlag

``AddManualFlag`` powers the "manually add a flag" UI affordance: it builds a
domain :class:`Flag` from the user's input and persists it via ``FlagRepository.add``
(a SINGLE insert that leaves the conversation's other flags intact — never the
wholesale ``replace_all`` recompute the pipeline uses).

Scenarios:
- Builds + persists a flag with the supplied fields.
- Returns the persisted flag (server-assigned id / created_at populated).
- Defaults severity to ``info`` and verdict to ``None`` when omitted.
- ``add`` leaves any pre-existing flags on the conversation untouched.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.fit.application.use_cases.add_flag import AddManualFlag
from features.fit.domain.models import Flag
from shared.db.enums import FlagSeverity, FlagType, FlagVerdict
from tests.fakes.fit_fakes import InMemoryFlagRepository

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()


def _make_uc(repo: InMemoryFlagRepository) -> AddManualFlag:
    return AddManualFlag(flags=repo)


class TestAddManualFlagBuildsAndPersists:
    async def test_returns_a_flag(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.goal_fit,
            target="Senior role",
            message="Below target",
            severity=FlagSeverity.warn,
            verdict=FlagVerdict.below_target,
        )
        assert isinstance(result, Flag)

    async def test_carries_supplied_fields(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.goal_fit,
            target="Senior role",
            message="Below target",
            severity=FlagSeverity.warn,
            verdict=FlagVerdict.below_target,
        )
        assert result.conversation_id == CONV_ID
        assert result.type is FlagType.goal_fit
        assert result.target == "Senior role"
        assert result.message == "Below target"
        assert result.severity is FlagSeverity.warn
        assert result.verdict is FlagVerdict.below_target

    async def test_persists_in_repository(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.profile_gap,
            target="Kubernetes",
            message="No K8s experience on the CV.",
            severity=FlagSeverity.info,
            verdict=None,
        )
        stored = await repo.list_by_conversation(CONV_ID)
        assert len(stored) == 1
        assert stored[0].target == "Kubernetes"

    async def test_assigns_server_fields(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.low_confidence,
            target="compensation",
            message="Pay not stated.",
            severity=FlagSeverity.info,
            verdict=None,
        )
        # The fake mirrors the Postgres adapter: id + created_at assigned on persist.
        assert result.id is not None
        assert result.created_at is not None


class TestAddManualFlagDefaults:
    async def test_severity_defaults_to_info(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.profile_gap,
            target="Go",
            message="No Go on the CV.",
        )
        assert result.severity is FlagSeverity.info

    async def test_verdict_defaults_to_none(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        result = await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.profile_gap,
            target="Go",
            message="No Go on the CV.",
        )
        assert result.verdict is None


class TestAddManualFlagLeavesOthersIntact:
    async def test_add_does_not_replace_existing_flags(self) -> None:
        repo = InMemoryFlagRepository()
        # Seed a pipeline-computed flag first.
        await repo.replace_all(
            CONV_ID,
            [
                Flag(
                    conversation_id=CONV_ID,
                    type=FlagType.low_confidence,
                    target="role_title",
                    message="Role title uncertain.",
                )
            ],
        )
        uc = _make_uc(repo)
        await uc.execute(
            conversation_id=CONV_ID,
            type=FlagType.goal_fit,
            target="Senior role",
            message="Below target",
            severity=FlagSeverity.warn,
            verdict=FlagVerdict.below_target,
        )
        stored = await repo.list_by_conversation(CONV_ID)
        # Both the original and the manually added flag are present.
        assert len(stored) == 2
        targets = {f.target for f in stored}
        assert targets == {"role_title", "Senior role"}
