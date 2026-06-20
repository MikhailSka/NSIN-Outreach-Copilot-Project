"""Unit tests for the ComputeFlags use-case (FR-08).

Production module under test — does NOT exist yet (RED phase):
    features.fit.application.use_cases.compute_flags.ComputeFlags

Scenarios:
- Calling execute persists the computed flags via the repository.
- A second call with a fresh context REPLACES the previous flags (no accumulation).
- The returned list matches what was passed to replace_all.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from features.fit.application.use_cases.compute_flags import ComputeFlags
from features.fit.domain.models import FitContext
from shared.db.enums import FlagType
from tests.fakes.fit_fakes import InMemoryFlagRepository

pytestmark = pytest.mark.asyncio

CONV_ID = uuid4()


def _make_uc(repo: InMemoryFlagRepository) -> ComputeFlags:
    return ComputeFlags(flags=repo)


class TestComputeFlagsExecute:
    async def test_execute_returns_list_of_flags(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        assert isinstance(result, list)

    async def test_execute_persists_flags_in_repository(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        await uc.execute(conversation_id=CONV_ID, context=ctx)
        stored = await repo.list_by_conversation(CONV_ID)
        assert len(stored) > 0

    async def test_execute_assigns_ids_to_flags(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        assert all(f.id is not None for f in result)

    async def test_execute_assigns_created_at_to_flags(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        assert all(f.created_at is not None for f in result)

    async def test_execute_goal_fit_flag_present_for_matching_role(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext(
            target_roles=["Architect"],
            role_title="Cloud Architect",
        )
        result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        types = [f.type for f in result]
        assert FlagType.goal_fit in types

    async def test_second_execute_replaces_previous_flags(self) -> None:
        """replace_all semantics: a second compute should not accumulate old flags."""
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)

        # First run — produces one goal_fit flag.
        ctx1 = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
        )
        await uc.execute(conversation_id=CONV_ID, context=ctx1)

        # Second run — different context; previous flags for this conversation
        # should be gone and only the new set persisted.
        ctx2 = FitContext(
            target_roles=["Solution Architect"],
            role_title="Solution Architect",
            position_requirements=["Kubernetes"],
            profile_text="",
        )
        await uc.execute(conversation_id=CONV_ID, context=ctx2)

        stored = await repo.list_by_conversation(CONV_ID)
        types = [f.type for f in stored]
        # The second context produces goal_fit + profile_gap (Kubernetes gap).
        assert FlagType.profile_gap in types

    async def test_second_execute_does_not_duplicate_flags(self) -> None:
        """After two runs on the same conversation, only the second batch remains."""
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)

        ctx = FitContext(
            target_roles=["Architect"],
            role_title="Cloud Architect",
        )
        first_result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        second_result = await uc.execute(conversation_id=CONV_ID, context=ctx)

        stored = await repo.list_by_conversation(CONV_ID)
        # Count must match the second result, NOT 2x the first.
        assert len(stored) == len(second_result)

    async def test_flags_for_other_conversation_not_affected(self) -> None:
        """replace_all only touches the specified conversation_id."""
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        other_conv_id = uuid4()

        # Seed flags for another conversation first.
        ctx_other = FitContext(
            target_roles=["Architect"],
            role_title="Architect",
        )
        await uc.execute(conversation_id=other_conv_id, context=ctx_other)
        flags_before = await repo.list_by_conversation(other_conv_id)

        # Now run for CONV_ID.
        ctx_main = FitContext(
            target_roles=["Engineer"],
            role_title="Engineer",
        )
        await uc.execute(conversation_id=CONV_ID, context=ctx_main)

        # Other conversation's flags must be untouched.
        flags_after = await repo.list_by_conversation(other_conv_id)
        assert [f.id for f in flags_after] == [f.id for f in flags_before]

    async def test_empty_context_returns_empty_list(self) -> None:
        repo = InMemoryFlagRepository()
        uc = _make_uc(repo)
        ctx = FitContext()
        result = await uc.execute(conversation_id=CONV_ID, context=ctx)
        assert result == []
