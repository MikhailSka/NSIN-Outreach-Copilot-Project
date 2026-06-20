"""ProposeAiEdit use case (FR-19 ai_edit — the propose half).

Runs the ``ai_edit`` action over an EXISTING conversation: it loads the grounding
(the conversation's current editable state + its recent verbatim thread + the active
research brief + the owner's profile/goals), builds the prompt, calls the LLM, and
validates the raw JSON with :class:`AiEditPayload` (one retry on bad JSON / schema
error). It returns an :class:`AiEditResult` — a structured ``proposed_patch`` or a
refusal — and **persists nothing**.

The defining FR-19 / NFR-06 behaviour is the **safe-refusal discipline**, modelled on
``ClassifyRelevance``: this use-case must NEVER raise and must NEVER fabricate. So:

- An out-of-scope, ungrounded, or off-limits instruction returns ``grounded=False`` +
  a reason and no patch — enforced twice: the prompt asks the model to refuse, and
  :meth:`AiEditPayload.to_result` re-checks the whitelist so a model that ignores the
  prompt still cannot smuggle an off-limits op through.
- A provider failure (the LLM raises) or output that is unparseable after the single
  retry degrades to a safe refusal (``grounded=False`` + a reason), NOT a 500 — the
  conversation is untouched either way.

Depends only on read ports (conversation/message/brief repos + profile/goals) and the
``LLMProvider`` — no write port — so by construction it cannot persist. Unit-tested
against in-memory fakes + ``FakeLLM`` with scripted JSON.
"""

from __future__ import annotations

from uuid import UUID

import pydantic

from features.ai_edit.application.prompts import EditGrounding, build_ai_edit_prompt
from features.ai_edit.application.schema import AiEditPayload
from features.ai_edit.domain.models import AiEditResult
from features.profile.application.ports.outbound import (
    GoalsRepository,
    ProfileRepository,
)
from features.research.application.ports.outbound import ResearchBriefRepository
from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
    MessageRepository,
)
from orchestrator.pipeline import _goals_summary
from shared.errors import AppError, NotFoundError
from shared.llm.json_extract import extract_json_text
from shared.llm.port import LLMProvider

# FR-19: schema-validated with exactly one automatic retry → at most two attempts
# (mirrors ClassifyRelevance / GenerateDraft).
_MAX_ATTEMPTS = 2

# How many of the most recent thread messages to include as grounding. The whole
# thread can be long; the tail carries the context an edit instruction needs without
# bloating the prompt.
_THREAD_TAIL = 8

# The safe refusal returned when the provider is unavailable or its output never
# validates — never a fabricated patch, never a raise (NFR-06).
_UNAVAILABLE_REASON = (
    "The assistant is unavailable right now; no change was proposed. Please retry."
)


class ProposeAiEdit:
    """Propose a grounded structured patch for an instruction, or refuse (FR-19)."""

    def __init__(
        self,
        llm: LLMProvider,
        conversations: ConversationRepository,
        contacts: ContactRepository,
        messages: MessageRepository,
        briefs: ResearchBriefRepository,
        profiles: ProfileRepository,
        goals: GoalsRepository,
        *,
        prompt_override: str | None = None,
    ) -> None:
        self._llm = llm
        self._conversations = conversations
        self._contacts = contacts
        self._messages = messages
        self._briefs = briefs
        self._profiles = profiles
        self._goals = goals
        # FR-14: the per-action (``ai_edit``) prompt-override template, or None → the
        # built-in ai_edit prompt. Resolved + injected by the composition root.
        self._prompt_override = prompt_override

    async def execute(
        self,
        *,
        conversation_id: UUID,
        instruction: str,
        context: str | None = None,
    ) -> AiEditResult:
        # 404 is the one thing that DOES surface (the conversation must exist before we
        # can edit it); everything downstream degrades to a refusal instead of raising.
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"Conversation {conversation_id} does not exist")

        grounding = await self._build_grounding(conversation_id, conversation)
        prompt = build_ai_edit_prompt(
            instruction=instruction,
            context=context,
            grounding=grounding,
            override=self._prompt_override,
        )
        payload = await self._propose_with_retry(prompt)
        if payload is None:
            # Provider unavailable / unparseable after retry: refuse safely (NFR-06),
            # never a 500, never a fabricated patch.
            return AiEditResult(grounded=False, refusal_reason=_UNAVAILABLE_REASON)

        # ``to_result`` re-enforces the whitelist + grounded/patch coherence, so an
        # off-limits or empty-but-grounded payload becomes a refusal here.
        return payload.to_result()

    async def _propose_with_retry(self, prompt: str) -> AiEditPayload | None:
        """Generate and schema-validate, retrying once on bad JSON / schema error.

        Returns ``None`` (never raises) after the final failed attempt or when the
        provider itself errors, so the caller can fall back to a safe refusal.
        """
        for attempt in range(_MAX_ATTEMPTS):
            try:
                raw = await self._llm.generate(prompt)
                return AiEditPayload.model_validate_json(extract_json_text(raw))
            except (pydantic.ValidationError, ValueError):
                # Malformed JSON or schema violation: retry once, then give up.
                if attempt == _MAX_ATTEMPTS - 1:
                    return None
            except AppError:
                # Provider failure (e.g. ProviderError): do not retry a downed
                # provider — fall back to a safe refusal at once.
                return None
        return None

    async def _build_grounding(self, conversation_id: UUID, conversation) -> EditGrounding:  # noqa: ANN001
        """Assemble the read-only grounding for the prompt from the current state.

        Reads the conversation's scalar state + linked contact (for
        ``recruiter_company``), the recent verbatim thread tail, the active research
        brief (when one exists), and the owner's profile/goals — the same grounding
        sources research/drafting use (FR-01), so a fit claim can be judged supported
        or refused.
        """
        recruiter_company: str | None = None
        if conversation.contact_id is not None:
            contact = await self._contacts.get(conversation.contact_id)
            if contact is not None:
                recruiter_company = contact.recruiter_company

        messages = await self._messages.list_by_conversation(conversation_id)
        thread = [
            f"{m.direction.value.upper()}: {m.body}" for m in messages[-_THREAD_TAIL:]
        ]

        brief = await self._briefs.get_by_conversation(conversation_id)
        profile_text = await self._profiles.get_grounding_text()
        goals = await self._goals.get()

        return EditGrounding(
            role_title=conversation.role_title,
            status=conversation.status.value if conversation.status is not None else None,
            stage=conversation.stage.value if conversation.stage is not None else None,
            next_action=conversation.next_action,
            notes=conversation.notes,
            recruiter_company=recruiter_company,
            hiring_company=conversation.hiring_company,
            thread=thread,
            has_brief=brief is not None,
            company_summary=brief.company_summary if brief else None,
            company_size=brief.company_size if brief else None,
            relevance_notes=brief.relevance_notes if brief else None,
            news=list(brief.news) if brief else [],
            position_requirements=list(brief.position_requirements) if brief else [],
            position_responsibilities=(
                list(brief.position_responsibilities) if brief else []
            ),
            profile_text=profile_text or None,
            goals_summary=_goals_summary(goals),
        )
