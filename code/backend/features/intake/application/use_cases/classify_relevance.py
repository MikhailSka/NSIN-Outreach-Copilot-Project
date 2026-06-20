"""ClassifyRelevance use case (FR-04 relevance gate).

Runs one LLM classification for a message and returns the verdict as a
:class:`ClassificationResult`. The raw model output is validated with
:class:`ClassificationPayload`; invalid JSON or a schema violation triggers exactly
one retry.

The classifier is given the message body plus (when known) the **sender + subject** —
a ``no-reply@`` / ``marketing@`` sender or a promo subject is strong evidence of bulk
mail that the body alone often hides, which is what lets the gate reject ads /
newsletters / transactional notifications instead of waving them through.

The defining FR-04 rule is the **error path**: a classifier that is unavailable
(the provider raises) or that produces unparseable output twice must NEVER raise and
must NEVER drop a possible opportunity. In that case the use-case returns an
include-by-default verdict — ``is_recruitment=True`` (so :func:`should_include` keeps
it in the pipeline), ``category=other``, ``confidence=0.0``, and
``classified_by="unavailable"`` so the fallback is auditable and the message can be
flagged "unclassified" for the user.

Depends only on the ``LLMProvider`` port (no SQLAlchemy, no FastAPI, no repository —
the gate is a pure decision), so it is unit-tested against ``FakeLLM``.
"""

from datetime import UTC, datetime

import pydantic

from features.intake.application.prompts import build_classification_prompt
from features.intake.application.schema import ClassificationPayload
from features.intake.domain.models import ClassificationResult
from shared.analytics.recording import record_action_safely
from shared.db.enums import ActionEventType, MessageCategory
from shared.errors import AppError
from shared.llm.json_extract import extract_json_text
from shared.llm.port import LLMProvider

# FR-04: schema-validated with exactly one automatic retry → at most two attempts.
_MAX_ATTEMPTS = 2

# The include-by-default verdict used when the classifier cannot be reached or its
# output never validates: kept recruitment-positive so it survives the gate.
_CLASSIFIED_BY_LLM = "llm"
_CLASSIFIED_BY_UNAVAILABLE = "unavailable"


class ClassifyRelevance:
    """Classify a message as recruitment vs noise (FR-04); never drops on failure."""

    def __init__(
        self,
        llm: LLMProvider,
        *,
        prompt_override: str | None = None,
        recorder=None,  # noqa: ANN001 - ActionEventRecorder | None (avoid import cycle)
    ) -> None:
        self._llm = llm
        # FR-14: the per-action (``filter``) prompt-override template, or None → the
        # built-in classification prompt. Resolved + injected by the composition root.
        self._prompt_override = prompt_override
        # FR-13 / ADR-016: best-effort analytics recorder, or None (no recording).
        self._recorder = recorder

    async def execute(
        self,
        *,
        message_body: str,
        sender: str | None = None,
        subject: str | None = None,
        occurred_at: datetime | None = None,
    ) -> ClassificationResult:
        payload = await self._classify_with_retry(message_body, sender, subject)
        if payload is None:
            # Classifier unavailable / unparseable: include by default (FR-04 error
            # path) so a possible opportunity is never silently skipped. No action_event
            # is recorded — the gate did no real work (FR-13: the unavailable fallback is
            # not a completed filter action).
            return ClassificationResult(
                is_recruitment=True,
                category=MessageCategory.other,
                confidence=0.0,
                classified_by=_CLASSIFIED_BY_UNAVAILABLE,
            )
        # A real classification ran → record the ``filter`` action. ``occurred_at`` is
        # the message's event date (its received/sent date) when the caller supplies it
        # — bucketing a backdated import correctly — else now (FR-13 / ADR-016).
        await record_action_safely(
            self._recorder,
            ActionEventType.filter,
            occurred_at=occurred_at or datetime.now(UTC),
            conversation_id=None,  # filter precedes any conversation (triage/pre-filter)
        )
        return ClassificationResult(
            is_recruitment=payload.is_recruitment,
            category=payload.category,
            confidence=payload.confidence,
            classified_by=_CLASSIFIED_BY_LLM,
        )

    async def _classify_with_retry(
        self,
        message_body: str,
        sender: str | None = None,
        subject: str | None = None,
    ) -> ClassificationPayload | None:
        """Generate and schema-validate, retrying once on bad JSON / schema error.

        Returns ``None`` (never raises) after the final failed attempt or when the
        provider itself errors, so the caller can fall back to include-by-default.
        """
        prompt = build_classification_prompt(
            message_body, sender=sender, subject=subject, override=self._prompt_override
        )
        for attempt in range(_MAX_ATTEMPTS):
            try:
                raw = await self._llm.generate(prompt)
                return ClassificationPayload.model_validate_json(extract_json_text(raw))
            except (pydantic.ValidationError, ValueError):
                # ``model_validate_json`` raises ValidationError for both malformed
                # JSON and schema violations; retry once, then give up.
                if attempt == _MAX_ATTEMPTS - 1:
                    return None
            except AppError:
                # Provider failure (e.g. ProviderError): the classifier is
                # unavailable. Do not retry a downed provider — fall back at once.
                return None
        return None
