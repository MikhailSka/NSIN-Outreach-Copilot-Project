"""GenerateDraft use case (FR-07).

Drives one LLM run to produce a tailored reply draft for a conversation and
persists it. The flow encodes the FR-07 rules:

- **Profile required.** Drafting needs the candidate's experience to ground its
  fit points, so an empty / whitespace-only ``profile_text`` raises
  :class:`ValidationError` immediately — the LLM is **not** called and nothing is
  stored. The user must upload a CV first.
- **Schema-validated with one retry.** The raw model output is validated with
  :class:`DraftPayload`. Invalid JSON or a schema violation triggers exactly one
  retry; if the second attempt also fails the use-case raises
  :class:`ValidationError` and persists **nothing** (no half-written draft).
- **Regeneration keeps one current.** On success the existing current draft is
  demoted *before* the new one is added, so a conversation always has exactly one
  ``is_current=True`` draft while older versions are retained (1:N history).

Depends only on the ``LLMProvider`` and ``DraftRepository`` ports (no SQLAlchemy,
no FastAPI), so it is unit-tested against ``FakeLLM`` + the in-memory repository.
"""

from datetime import UTC, datetime
from uuid import UUID

import pydantic

from features.drafting.application.ports.outbound import DraftRepository
from features.drafting.application.prompts import build_draft_prompt
from features.drafting.application.schema import DraftPayload
from features.drafting.domain.models import Draft, DraftContext
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType, DraftTone
from shared.errors import ValidationError
from shared.llm.json_extract import extract_json_text
from shared.llm.port import LLMProvider

# FR-07: schema-validated with exactly one automatic retry → at most two attempts.
_MAX_ATTEMPTS = 2


class GenerateDraft:
    """Generate a tailored reply draft and persist it (FR-07)."""

    def __init__(
        self,
        llm: LLMProvider,
        drafts: DraftRepository,
        *,
        prompt_override: str | None = None,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._llm = llm
        self._drafts = drafts
        # FR-14: the per-action (``draft``) prompt-override template, or None → the
        # built-in drafting prompt. Resolved + injected by the composition root.
        self._prompt_override = prompt_override
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        conversation_id: UUID,
        profile_text: str,
        context: DraftContext,
        tone: DraftTone = DraftTone.warm_professional,
        length_target: int = 150,
    ) -> Draft:
        # FR-07: drafting is impossible without the candidate's experience to
        # ground it. Fail before touching the LLM or the store.
        if not profile_text or not profile_text.strip():
            raise ValidationError("No active profile; upload your CV before drafting")

        payload = await self._generate_with_retry(
            profile_text=profile_text,
            context=context,
            tone=tone,
            length_target=length_target,
        )

        # Demote the previous current draft only once we have a valid replacement,
        # so a failed generation never leaves the conversation with no current draft.
        await self._drafts.demote_current(conversation_id)
        saved = await self._drafts.add(
            Draft(
                conversation_id=conversation_id,
                body=payload.body,
                tone=tone,
                length_target=length_target,
                included_points=list(payload.included_points),
                is_current=True,
                edited_by_user=False,
            )
        )
        # Record the AI ``draft`` action once persisted (the moment is the event date —
        # no source date for the generation). Best-effort: a recorder failure must not
        # fail drafting (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.draft,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )
        return saved

    async def _generate_with_retry(
        self,
        *,
        profile_text: str,
        context: DraftContext,
        tone: DraftTone,
        length_target: int,
    ) -> DraftPayload:
        """Generate and schema-validate, retrying once on bad JSON / schema error.

        Raises :class:`ValidationError` after the final failed attempt so the
        caller persists nothing.
        """
        prompt = build_draft_prompt(
            profile_text=profile_text,
            context=context,
            tone=tone,
            length_target=length_target,
            override=self._prompt_override,
        )
        for attempt in range(_MAX_ATTEMPTS):
            raw = await self._llm.generate(prompt)
            try:
                return DraftPayload.model_validate_json(extract_json_text(raw))
            except (pydantic.ValidationError, ValueError):
                # ``model_validate_json`` raises ValidationError for both malformed
                # JSON and schema violations; retry once, then fail.
                if attempt == _MAX_ATTEMPTS - 1:
                    raise ValidationError(
                        "Draft generation failed validation after retry"
                    ) from None
        # Unreachable: the loop either returns or raises above.
        raise ValidationError("Draft generation failed validation after retry")
