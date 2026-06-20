"""Unit tests for build_draft_context (FR-07/FR-10 grounding assembly).

Verifies the coordination-seam mapper pulls the recruiter + position detail from the
extraction, the requirements/relevance from the brief, the stage through, and the
verbatim thread into ``ThreadMessage`` records keyed by direction — and degrades to a
thin context when a source is absent.
"""

from datetime import UTC, datetime
from uuid import uuid4

from features.extraction.domain.models import Extraction
from features.research.domain.models import Brief
from features.tracking.domain.models import Message
from orchestrator.draft_context import build_draft_context
from shared.db.enums import (
    Channel,
    ConversationStage,
    Direction,
    MessageSource,
    Seniority,
)


def _msg(direction: Direction, body: str) -> Message:
    return Message(
        direction=direction,
        channel=Channel.email,
        body=body,
        source=MessageSource.import_,
        sent_at=datetime(2026, 5, 1, 9, 0, tzinfo=UTC),
    )


class TestBuildDraftContext:
    def test_maps_recruiter_and_position_detail_from_extraction(self) -> None:
        extraction = Extraction(
            conversation_id=uuid4(),
            hiring_company="Point72",
            recruiter_name="Marta Jeziak",
            recruiter_company="Talent Partners",
            is_via_agency=True,
            role_title="Software Engineer",
            seniority=Seniority.senior,
            location="Warsaw",
            compensation="PLN 30k",
            tech_stack=["Python", "Kafka"],
            key_points=["Remote-friendly"],
        )
        ctx = build_draft_context(extraction=extraction, brief=None, stage=None)
        assert ctx.recruiter_name == "Marta Jeziak"
        assert ctx.recruiter_company == "Talent Partners"
        assert ctx.is_via_agency is True
        assert ctx.hiring_company == "Point72"
        assert ctx.role_title == "Software Engineer"
        assert ctx.seniority == Seniority.senior
        assert ctx.tech_stack == ["Python", "Kafka"]

    def test_maps_requirements_and_relevance_from_brief(self) -> None:
        brief = Brief(
            conversation_id=uuid4(),
            researched_company="Point72",
            position_requirements=["Python", "PostgreSQL"],
            relevance_notes="Strong overlap.",
        )
        ctx = build_draft_context(extraction=None, brief=brief, stage=None)
        assert ctx.position_requirements == ["Python", "PostgreSQL"]
        assert ctx.relevance_notes == "Strong overlap."

    def test_carries_the_stage(self) -> None:
        ctx = build_draft_context(
            extraction=None, brief=None, stage=ConversationStage.interview
        )
        assert ctx.stage is ConversationStage.interview

    def test_maps_messages_to_thread_by_direction(self) -> None:
        messages = [
            _msg(Direction.inbound, "Hi, are you interested?"),
            _msg(Direction.outbound, "Yes, happy to chat."),
        ]
        ctx = build_draft_context(
            extraction=None, brief=None, stage=None, messages=messages
        )
        assert len(ctx.thread) == 2
        assert ctx.thread[0].from_candidate is False
        assert ctx.thread[0].body == "Hi, are you interested?"
        assert ctx.thread[1].from_candidate is True

    def test_thin_context_when_all_sources_absent(self) -> None:
        ctx = build_draft_context(extraction=None, brief=None, stage=None)
        assert ctx.recruiter_name is None
        assert ctx.thread == []
        assert ctx.position_requirements == []
