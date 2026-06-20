"""ExtractOpportunity use case (FR-05 / NFR-06).

Drives one LLM extraction for a conversation and persists the schema-valid
result. The flow encodes the FR-05 / NFR-06 rules:

- **Edited guard.** If an extraction already exists and the user has edited it,
  a normal (``force=False``) re-extraction returns the existing record untouched
  and does **not** call the LLM — user edits are never silently clobbered.
  ``force=True`` overrides this and re-extracts.
- **Schema-validated with one retry.** The raw model output is validated with
  :class:`ExtractionPayload`. Invalid JSON or a schema violation triggers exactly
  one retry; if the second attempt also fails the use-case raises
  :class:`ValidationError` and persists **nothing** (the message is left for
  manual entry — never stored as a guess).
- **Never fabricate.** Only validated fields are mapped onto the domain object;
  absent fields stay ``None`` / empty.
- **Company backstop.** When the model names no company at all (both hiring and
  recruiter null) and the caller passes the sender's address, the sender's email
  DOMAIN fills ``recruiter_company`` (e.g. ``mszlosarek@exadel.com`` -> "Exadel"),
  skipping consumer / ATS providers (:func:`company_from_email`). This never
  overrides a model-found value and never invents a hiring (client) company — it
  only stops an agency lead from reading as "Unknown company".

Depends only on the ``LLMProvider`` and ``ExtractionRepository`` ports (no
SQLAlchemy, no FastAPI), so it is unit-tested against ``FakeLLM`` + the in-memory
repository.
"""

from datetime import UTC, datetime
from uuid import UUID

import pydantic

from features.extraction.application.ports.outbound import ExtractionRepository
from features.extraction.application.prompts import build_extraction_prompt
from features.extraction.application.schema import ExtractionPayload
from features.extraction.domain.models import Extraction
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType
from shared.errors import ValidationError
from shared.llm.json_extract import extract_json_text as _extract_json_text
from shared.llm.port import LLMProvider
from shared.text.company import company_from_email

# FR-05: schema-validated with exactly one automatic retry → at most two attempts.
_MAX_ATTEMPTS = 2


class ExtractOpportunity:
    """Extract a structured opportunity from a message and persist it (FR-05)."""

    def __init__(
        self,
        llm: LLMProvider,
        extractions: ExtractionRepository,
        *,
        prompt_override: str | None = None,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._llm = llm
        self._extractions = extractions
        # FR-14: the per-action (``extract``) prompt-override template, or None → the
        # built-in extraction prompt. Resolved + injected by the composition root.
        self._prompt_override = prompt_override
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        conversation_id: UUID,
        source_message_id: UUID | None,
        message_body: str,
        sender_email: str | None = None,
        force: bool = False,
    ) -> Extraction:
        existing = await self._extractions.get_by_conversation(conversation_id)
        # Re-running extraction must not overwrite user-edited fields without
        # confirmation (FR-05): return the user's record, skip the LLM entirely. No
        # action_event is recorded here — no work was done (FR-13 idempotency: don't
        # double-record a skipped re-run).
        if existing is not None and existing.edited_by_user and not force:
            return existing

        payload = await self._extract_with_retry(message_body, sender_email)

        # Company backstop (FR-05): only when the model named no company at all, fall back
        # to the sender's email domain as recruiter_company. Never overrides a model value;
        # never invents a hiring (client) company.
        hiring_company = payload.hiring_company
        recruiter_company = payload.recruiter_company
        if hiring_company is None and recruiter_company is None:
            recruiter_company = company_from_email(sender_email)

        extraction = Extraction(
            conversation_id=conversation_id,
            source_message_id=source_message_id,
            hiring_company=hiring_company,
            recruiter_company=recruiter_company,
            is_via_agency=payload.is_via_agency,
            role_title=payload.role_title,
            recruiter_name=payload.recruiter_name,
            seniority=payload.seniority,
            employment_type=payload.employment_type,
            location=payload.location,
            remote=payload.remote,
            compensation=payload.compensation,
            tech_stack=list(payload.tech_stack),
            key_points=list(payload.key_points),
            job_url=payload.job_url,
            intent=payload.intent,
            summary=payload.summary,
            confidence=dict(payload.confidence),
            edited_by_user=False,
        )
        saved = await self._extractions.upsert(extraction)
        # Record the AI ``extract`` action only once the result is persisted; the moment
        # is the event date (no source date exists for the AI work itself). Best-effort:
        # a recorder failure must not fail the extraction (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.extract,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )
        return saved

    async def _extract_with_retry(
        self, message_body: str, sender_email: str | None = None
    ) -> ExtractionPayload:
        """Generate and schema-validate, retrying once on bad JSON / schema error.

        Raises :class:`ValidationError` after the final failed attempt so the
        caller persists nothing and the message is flagged for manual entry.
        """
        prompt = build_extraction_prompt(
            message_body, sender=sender_email, override=self._prompt_override
        )
        for attempt in range(_MAX_ATTEMPTS):
            raw = await self._llm.generate(prompt)
            try:
                return ExtractionPayload.model_validate_json(_extract_json_text(raw))
            except (pydantic.ValidationError, ValueError):
                # ``model_validate_json`` raises ValidationError for both
                # malformed JSON and schema violations; retry once, then fail.
                if attempt == _MAX_ATTEMPTS - 1:
                    raise ValidationError(
                        "Extraction failed validation after retry; manual entry required"
                    ) from None
        # Unreachable: the loop either returns or raises above.
        raise ValidationError(
            "Extraction failed validation after retry; manual entry required"
        )
