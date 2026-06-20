"""ClassifyStage use case (FR-10) — derive a conversation's pipeline stage.

Every conversation is created at ``stage = new`` and, until now, only ever advanced
when the owner marked a reply *sent* through the app (``mark_sent`` → ``replied``).
A back-imported Gmail thread that is plainly mid-screening, scheduling a technical
interview, or holding an offer therefore stayed stuck at ``new`` — the AI never read
the thread to place it. This use-case closes that gap: it reads the **whole verbatim
thread** (not just the latest message) and moves the conversation to the stage the
thread actually supports.

Two independent signals are combined so the result is both *accurate* and *safe*:

- **Structural floor** (``structural_stage_floor``, pure/deterministic): message
  directions alone give a reliable lower bound — once the owner has replied it cannot
  still be ``new``. This fires even when the model is unavailable.
- **LLM read** (content): the model classifies the thread among the observable stages
  ``new | replied | in_conversation | interview | offer``. Only the model can spot an
  interview being scheduled or an offer extended (and it reads EN/PL/RU alike). Its
  JSON is schema-validated (NFR-06) and degrades to ``None`` on any failure, leaving
  the floor in charge.

The two are merged by ``advance_stage`` — a **monotonic** rule: the AI only ever pushes
a conversation FORWARD, never regressing a stage a human (or ``mark_sent``) already set
and never reopening a ``closed`` one. When the merged target equals the current stage
the use-case is a no-op (no spurious ``stage_event``). A real transition is written the
same append-only way as :class:`ChangeStage`: a ``stage_event`` plus the conversation's
current ``stage``.

Depends only on the tracking outbound ports + the shared ``LLMProvider`` (no
SQLAlchemy, no FastAPI), so it is unit-tested against ``FakeLLM`` + in-memory repos.
"""

from dataclasses import replace
from uuid import UUID

import pydantic
from pydantic import BaseModel, field_validator

from features.tracking.application.ports.outbound import (
    ConversationRepository,
    MessageRepository,
    StageEventRepository,
)
from features.tracking.domain.models import Message, StageEvent
from features.tracking.domain.rules import advance_stage, structural_stage_floor
from shared.db.enums import ConversationStage, Direction
from shared.llm.json_extract import extract_json_text
from shared.llm.port import LLMProvider

# Per-message body cap in the prompt — threads can be long; the stage signal lives in
# the framing ("let's schedule the technical interview"), not in pasted JDs, so a
# generous cap keeps the prompt bounded without losing the cue.
_BODY_CAP = 2000

# The only stages the LLM may emit — the thread-OBSERVABLE ones. ``researching`` is an
# internal prep state and ``closed`` is a human/terminal decision (it needs an outcome,
# FR-10), so neither is offered to the model; the schema degrades anything else to None.
_CLASSIFIABLE: frozenset[ConversationStage] = frozenset(
    {
        ConversationStage.new,
        ConversationStage.replied,
        ConversationStage.in_conversation,
        ConversationStage.interview,
        ConversationStage.offer,
    }
)
_STAGE_VOCAB = "new | replied | in_conversation | interview | offer"


class _StageClassification(BaseModel):
    """Schema-validated LLM output for the stage read (NFR-06 boundary).

    Tolerant by design: a capitalised/whitespaced label is coerced, and anything
    outside the classifiable vocabulary (junk, ``researching``, ``closed``) degrades
    to ``None`` rather than failing — a missing read just hands control to the floor.
    """

    stage: ConversationStage | None = None

    @field_validator("stage", mode="before")
    @classmethod
    def _coerce_stage(cls, value: object) -> object:
        if value is None or isinstance(value, ConversationStage):
            return value if value in _CLASSIFIABLE or value is None else None
        if isinstance(value, str):
            try:
                stage = ConversationStage(value.strip().lower())
            except ValueError:
                return None
            return stage if stage in _CLASSIFIABLE else None
        return None


def _render_thread(messages: list[Message]) -> str:
    """Render the verbatim thread oldest-first, each message labelled by direction.

    ``You`` marks the owner's outbound replies, ``Recruiter`` the inbound side — the
    interplay is what places the conversation, so the labels matter as much as the text.
    """
    lines: list[str] = []
    for index, message in enumerate(messages, start=1):
        who = "You" if message.direction is Direction.outbound else "Recruiter"
        when = message.sent_at.date().isoformat() if message.sent_at else "?"
        body = (message.body or "").strip()[:_BODY_CAP]
        lines.append(f"[{index}] {who} ({when}):\n{body}")
    return "\n\n".join(lines)


def build_stage_prompt(messages: list[Message]) -> str:
    """Build the stage-classification instruction for a conversation's full thread."""
    return f"""You track how far along a job-search conversation is between a candidate \
("You") and a recruiter. Read the FULL thread below and decide the single stage it has \
reached, using ONLY what the messages explicitly say.

Stages (choose exactly one):
- "new": initial/cold outreach — only the recruiter has written, or the candidate has \
not engaged yet. An invitation to chat with no reply and nothing scheduled is still new.
- "replied": the candidate has answered, but it is still an early exchange (interest, \
basic questions) — no screening, interview, or offer yet.
- "in_conversation": an active back-and-forth — discussing the role, availability, CV, \
or screening questions — beyond the first reply, but no concrete interview is set.
- "interview": a concrete interview step is being scheduled, is confirmed, or has \
happened (phone screen, technical interview, or onsite).
- "offer": a concrete job offer or compensation package has been extended.

RULES:
1. Pick the FURTHEST stage the thread CLEARLY supports from the explicit text.
2. When torn between two stages, choose the EARLIER one — never inflate a hopeful pitch \
into an interview or offer.
3. Judge by content in any language (English, Polish, Russian, ...).
4. Output ONLY this JSON object, nothing else: {{"stage": "<{_STAGE_VOCAB}>"}}.

THREAD (oldest first):
\"\"\"
{_render_thread(messages)}
\"\"\"
"""


class ClassifyStage:
    """Read a conversation's thread and advance it to the stage it has reached (FR-10)."""

    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
        stage_events: StageEventRepository,
        llm: LLMProvider,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._stage_events = stage_events
        self._llm = llm

    async def execute(self, *, conversation_id: UUID) -> ConversationStage | None:
        """Classify and persist the stage; return the new stage, or ``None`` on no-op.

        No-op (returns ``None``, writes nothing) when the conversation is missing, is
        ``closed`` (terminal — the AI never reopens it), has no messages, or the merged
        target equals the current stage. Otherwise writes one append-only ``stage_event``
        and updates the conversation's ``stage``.
        """
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            return None
        current = conversation.stage or ConversationStage.new
        if current is ConversationStage.closed:
            return None

        messages = await self._messages.list_by_conversation(conversation_id)
        if not messages:
            return None

        floor = structural_stage_floor(messages)
        classified = await self._classify(messages)
        target = advance_stage(current, floor, classified)
        if target is current:
            return None

        await self._stage_events.add(
            StageEvent(
                conversation_id=conversation_id,
                from_stage=current,
                to_stage=target,
            )
        )
        await self._conversations.update(replace(conversation, stage=target))
        return target

    async def _classify(self, messages: list[Message]) -> ConversationStage | None:
        """Ask the LLM for the thread's stage; degrade to ``None`` on any failure.

        A provider error or unparsable/invalid response is swallowed deliberately: the
        structural floor still advances the stage off ``new`` (graceful degradation,
        NFR-04), so an offline model never blocks the obvious fix.
        """
        try:
            raw = await self._llm.generate(build_stage_prompt(messages))
            parsed = _StageClassification.model_validate_json(extract_json_text(raw))
            return parsed.stage
        except (pydantic.ValidationError, ValueError):
            return None
        except Exception:  # noqa: BLE001 — provider/infra failure: degrade to the floor
            return None
