"""Composition root — the single place external dependencies are wired (ADR-003).

Feature use-cases receive their ports from here. Inc 0 wires the LLM provider; Inc 3
(FR-01) adds the profile/goals factories. The HTTP layer obtains the request-scoped
``AsyncSession`` via ``Depends(get_session)`` and passes it to these factories, so
all dependency wiring stays in one place. Tests inject fakes directly and do not go
through this module.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from features.ai_edit.application.use_cases.apply_ai_edit import ApplyAiEdit
from features.ai_edit.application.use_cases.propose_ai_edit import ProposeAiEdit
from features.analytics.adapters.outbound.postgres.analytics_query import (
    PostgresAnalyticsQuery,
)
from features.analytics.application.ports.outbound import AnalyticsQuery
from features.analytics.application.use_cases.compute_analytics import ComputeAnalytics
from features.drafting.adapters.outbound.postgres.draft_repository import (
    PostgresDraftRepository,
)
from features.drafting.application.ports.outbound import DraftRepository
from features.drafting.application.use_cases.edit_draft import EditDraft
from features.drafting.application.use_cases.generate_draft import GenerateDraft
from features.extraction.adapters.outbound.postgres.extraction_repository import (
    PostgresExtractionRepository,
)
from features.extraction.application.ports.outbound import ExtractionRepository
from features.extraction.application.use_cases.edit_extraction import EditExtraction
from features.extraction.application.use_cases.extract_opportunity import (
    ExtractOpportunity,
)
from features.fit.adapters.outbound.postgres.flag_repository import (
    PostgresFlagRepository,
)
from features.fit.application.ports.outbound import FlagRepository
from features.fit.application.use_cases.add_flag import AddManualFlag
from features.fit.application.use_cases.compute_flags import ComputeFlags
from features.fit.application.use_cases.update_flag import UpdateFlag
from features.fit.domain.models import Flag
from features.intake.adapters.outbound.postgres.imported_email_repository import (
    PostgresImportedEmailRepository,
)
from features.intake.application.ports.outbound import (
    ConversationCreator,
    ImportedEmailStore,
    MailCursorStore,
)
from features.intake.application.use_cases.classify_relevance import ClassifyRelevance
from features.intake.application.use_cases.import_history import (
    AnalyzeImportedBatch,
    GetImportStatus,
    LoadGmailBatch,
    TriageImportedBatch,
)
from features.intake.application.sync_progress import (
    SyncProgressStore,
    sync_progress_store,
)
from features.intake.application.use_cases.ingest_paste import IngestPaste
from features.intake.application.use_cases.poll_and_capture import PollAndCapture
from features.intake.application.use_cases.sync_mailbox import SyncMailbox
from features.profile.adapters.outbound.document_extractor import FileDocumentExtractor
from features.profile.adapters.outbound.postgres.goals_repository import (
    SqlGoalsRepository,
)
from features.profile.adapters.outbound.postgres.profile_repository import (
    SqlProfileRepository,
)
from features.profile.application.ports.outbound import (
    DocumentTextExtractor,
    GoalsRepository,
    ProfileRepository,
)
from features.profile.application.use_cases.add_document import AddDocument
from features.profile.application.use_cases.delete_document import DeleteDocument
from features.profile.application.use_cases.list_documents import ListDocuments
from features.profile.application.use_cases.save_goals import SaveGoals
from features.research.adapters.outbound.postgres.research_brief_repository import (
    PostgresResearchBriefRepository,
)
from features.research.adapters.outbound.web.httpx_web import HttpxWebResearch
from features.research.application.ports.outbound import (
    ResearchBriefRepository,
    WebResearchPort,
)
from features.research.application.use_cases.build_brief import BuildBrief
from features.research.application.use_cases.edit_brief import EditBrief
from features.settings.adapters.outbound.docker.ollama_engine import DockerOllamaEngine
from features.settings.adapters.outbound.http.model_catalog import HttpxModelCatalog
from features.settings.adapters.outbound.oauth.gmail_oauth import GoogleGmailOAuthFlow
from features.settings.adapters.outbound.postgres.settings_repository import (
    PostgresSettingsRepository,
)
from features.settings.application.ports.outbound import (
    GmailOAuthFlow,
    ModelCatalog,
    OllamaEngine,
    SettingsRepository,
)
from features.settings.application.pull_progress import (
    PullProgressStore,
    pull_progress_store,
)
from features.settings.application.resolve import (
    resolve_llm_provider,
    resolve_prompt_for_action,
    resolve_provider_for_action,
    resolve_triage_provider,
)
from features.settings.application.use_cases.clear_key import ClearApiKey
from features.settings.application.use_cases.get_settings import GetSettings
from features.settings.application.use_cases.gmail_oauth import (
    CompleteGmailOAuth,
    DisconnectGmail,
    StartGmailAuth,
)
from features.settings.application.use_cases.list_models import ListModels
from features.settings.application.use_cases.pull_model import PullModel
from features.settings.application.use_cases.remove_model import RemoveModel
from features.settings.application.use_cases.search_catalog import SearchOllamaCatalog
from features.settings.application.use_cases.start_ollama import StartOllama
from features.settings.application.use_cases.start_pull_model import StartPullModel
from features.settings.application.use_cases.test_connection import TestConnection
from features.settings.application.use_cases.update_settings import UpdateSettings
from features.tracking.adapters.outbound.postgres.contact_repository import (
    PostgresContactRepository,
)
from features.tracking.adapters.outbound.postgres.conversation_query import (
    PostgresConversationQuery,
)
from features.tracking.adapters.outbound.postgres.conversation_repository import (
    PostgresConversationRepository,
)
from features.tracking.adapters.outbound.postgres.message_repository import (
    PostgresMessageRepository,
)
from features.tracking.adapters.outbound.postgres.note_repository import (
    PostgresNoteRepository,
)
from features.tracking.adapters.outbound.postgres.stage_event_repository import (
    PostgresStageEventRepository,
)
from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationQuery,
    ConversationRepository,
    DuplicateSuggestionPort,
    MessageRepository,
    NoteRepository,
    StageEventRepository,
)
from features.tracking.application.use_cases.append_message import AppendMessage
from features.tracking.application.use_cases.capture_message import CaptureMessage
from features.tracking.application.use_cases.change_stage import ChangeStage
from features.tracking.application.use_cases.classify_stage import ClassifyStage
from features.tracking.application.use_cases.create_conversation import (
    CreateConversation,
)
from features.tracking.application.use_cases.delete_conversation import (
    DeleteConversation,
)
from features.tracking.application.use_cases.get_conversation_detail import (
    GetConversationDetail,
)
from features.tracking.application.use_cases.add_note import AddNote
from features.tracking.application.use_cases.delete_note import DeleteNote
from features.tracking.application.use_cases.list_conversations import (
    ListConversations,
)
from features.tracking.application.use_cases.list_notes import ListNotes
from features.tracking.application.use_cases.mark_sent import MarkSent
from features.tracking.domain.models import Contact
from orchestrator.dedupe import DedupeConversations
from orchestrator.pipeline import PipelineOrchestrator
from orchestrator.regenerate import RegenerateDraftFlow
from orchestrator.research_only import RunResearch
from orchestrator.reset_history import ResetHistory
from shared.analytics.adapters.postgres_recorder import PostgresActionEventRecorder
from shared.analytics.recorder import ActionEventRecorder
from shared.db.engine import get_session
from shared.db.enums import Channel, FlagSeverity, FlagType, MessageSource
from shared.errors import ConfigurationError
from shared.llm.actions import LLMAction
from shared.llm.factory import build_llm_provider as _build_llm_provider
from shared.llm.factory import build_provider
from shared.llm.port import LLMProvider
from shared.mail.port import MailPort


def build_llm_provider() -> LLMProvider:
    """Wire the configured LLM provider (FR-14 / ADR-001).

    Delegates to the factory, which dispatches on ``settings.llm_provider`` and
    fails fast with a clear :class:`~shared.errors.ConfigurationError` for an
    unknown provider or a missing API key.
    """
    from app.settings import get_settings

    return _build_llm_provider(get_settings())


# --- Pipeline dependency seams (ADR-006) -----------------------------------
# These two functions are the FastAPI dependencies the pipeline router injects,
# and the single override point tests use to keep the now-pipeline-running
# ``POST /messages`` route off the network and off any live model. Production
# resolves the configured provider + the free httpx web adapter; the test client
# overrides both with in-memory fakes.


# Request-scoped session alias for dependency functions defined here (keeps the
# call out of an argument default → avoids ruff B008, the same idiom the routers
# use).
_SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def get_llm_provider(session: _SessionDep) -> LLMProvider:
    """FastAPI dependency: the RUNTIME-resolved LLM provider (SET-1 / FR-14).

    Resolution reads the single ``app_settings`` row and builds the provider from
    those DB values, so the dashboard's provider switch takes effect without an
    app restart. When no row is saved yet it falls back to the env-configured
    provider (default ``fake``) via ``build_llm_provider()``. FastAPI resolves the
    nested ``Depends(get_session)`` automatically; the ``api_client`` test fixture
    overrides this dependency wholesale, so the suite is unaffected.
    """
    return await resolve_llm_provider_from_session(session)


async def resolve_llm_provider_from_session(session: AsyncSession) -> LLMProvider:
    """Resolve the runtime global-default LLM provider over an explicit session.

    The same resolution ``get_llm_provider`` performs, but callable with any session
    rather than only as a FastAPI dependency — used by the ADR-006 background pipeline,
    which opens its OWN fresh session (a background task must not borrow the
    request-scoped one) and needs to build the provider exactly as the request path
    does so the dashboard provider switch is honoured off-request.
    """
    return await resolve_llm_provider(make_settings_repository(session))


async def resolve_override_provider(
    session: AsyncSession, provider: str, model: str
) -> LLMProvider:
    """Build a provider for an AD-HOC ``(provider, model)`` override (FR-14).

    Backs the per-action "run with model X" dropdown: the chosen provider/model is built
    once for a single reanalyze / research / regenerate, reading the stored credentials
    (Gemini key, Ollama base URL) from the settings row. Raises
    :class:`~shared.errors.ConfigurationError` when the provider needs a key that is not
    configured — the HTTP boundary maps that to a 4xx the dropdown surfaces.
    """
    settings = await make_settings_repository(session).get()
    return build_provider(
        provider,
        model,
        gemini_api_key=settings.gemini_api_key if settings else None,
        ollama_base_url=settings.ollama_base_url if settings else None,
    )


async def resolve_optional_override(
    session: AsyncSession, provider: str | None, model: str | None
) -> LLMProvider | None:
    """Build the ad-hoc per-run model override, or None when none was requested (FR-14).

    The action model-dropdowns post an optional ``(provider, model)``. When BOTH are
    present this builds that provider so the caller can thread it as the ``override`` that
    WINS over per-action config for this one run; otherwise it returns None and the action
    keeps its configured/default provider. One home for the "both-present" guard the three
    action endpoints (reanalyze / research / regenerate) and the background pipeline
    otherwise each re-implemented.
    """
    if not provider or not model:
        return None
    return await resolve_override_provider(session, provider, model)


async def get_triage_llm_provider(session: _SessionDep) -> LLMProvider:
    """FastAPI dependency: the CHEAP provider for the import triage step (ADR-014).

    The ``filter`` action's provider (FR-14 / ADR-015): same provider/keys as
    ``get_llm_provider`` but with the model defaulting to ``TRIAGE_MODEL`` (env) so bulk
    classification runs on a cheaper/faster model than extraction — unless a per-action
    ``filter`` override pins one. A separate seam from ``get_llm_provider`` so tests
    override it independently with a fake.
    """
    return await resolve_triage_provider(make_settings_repository(session))


# --- FR-14 / ADR-015: per-AI-action provider + prompt resolution -----------
# Each AI action resolves its OWN {provider, model, prompt}; unset keys inherit the
# global default. ``get_llm_provider`` (== the ``extract`` default) and
# ``get_triage_llm_provider`` (== the ``filter`` default) above already route through
# the same per-action resolver, so this factory covers the remaining actions
# (``research`` / ``draft`` / ``ai_edit``) plus any caller that wants an explicit one.


def get_provider_for_action(action: str):  # noqa: ANN201 - returns a FastAPI dependency
    """Build the FastAPI dependency that resolves ``action``'s provider (FR-14).

    The returned dependency takes the per-action provider override into account but
    **falls back to the global-default provider** (``Depends(get_llm_provider)``) when
    the action sets none. Depending on ``get_llm_provider`` as the base is what keeps
    the test seam intact: the ``api_client`` fixture (and the per-test ``_override``
    helpers) override ``get_llm_provider`` with a scripted ``FakeLLM``, and because
    FastAPI substitutes nested dependencies, that same fake flows into every
    per-action provider unless a real per-action override is configured. So an empty
    ``llm_action_config`` reproduces today's single-provider wiring exactly.
    """

    async def _dependency(
        session: _SessionDep,
        default: Annotated[LLMProvider, Depends(get_llm_provider)],
    ) -> LLMProvider:
        repo = make_settings_repository(session)
        stored = await repo.get()
        # No row, or no per-action {provider, model} override for this action → use the
        # injected global default (which the tests override). Only build a distinct
        # provider when this action actually pins one, so the default path is untouched.
        if stored is None or not _action_has_provider_override(stored, action):
            return default
        return await resolve_provider_for_action(repo, action)

    return _dependency


def _action_has_provider_override(stored, action: str) -> bool:  # noqa: ANN001
    """True when ``action`` configures its own ``provider`` or ``model`` (FR-14).

    A prompt-only override does NOT count here — it changes the template, not which
    provider/model answers — so a prompt override never forces us off the injected
    default provider (keeping the test seam and the €0 default intact).
    """
    entry = stored.action_config.get(action) if stored.action_config else None
    if not isinstance(entry, dict):
        return False
    return bool((entry.get("provider") or "").strip() or (entry.get("model") or "").strip())


async def resolve_action_prompt(session: AsyncSession, action: str) -> str | None:
    """Resolve ``action``'s per-action prompt-override template, or None (FR-14).

    Thin composition-root wrapper over ``resolve_prompt_for_action`` so the ``make_*``
    factories can fetch the template to inject into a use-case without importing the
    resolver everywhere.
    """
    return await resolve_prompt_for_action(make_settings_repository(session), action)


async def _action_provider_and_prompt(
    session: AsyncSession,
    action: str,
    default: LLMProvider,
    *,
    override: LLMProvider | None = None,
) -> tuple[LLMProvider, str | None]:
    """Resolve one action's ``(provider, prompt_override)`` for the ``make_*`` factories.

    ``default`` is the shared provider the endpoint injected via
    ``Depends(get_llm_provider)`` (overridden by tests). The action keeps that provider
    UNLESS it pins its own ``provider`` / ``model`` — exactly the rule
    ``get_provider_for_action`` applies — so an empty ``llm_action_config`` leaves the
    wiring (and the test seam) identical to today.

    ``override`` is the ad-hoc per-run model the action's model dropdown posted (FR-14).
    When present it ALWAYS wins — over both the per-action config and the default —
    because the user picked it explicitly for THIS run; the per-action config is a
    standing preference, the dropdown is a deliberate one-off. The prompt-override
    template is resolved independently of provider (a model dropdown changes which model
    answers, not the template), so an override still runs under the action's configured
    prompt.
    """
    repo = make_settings_repository(session)
    stored = await repo.get()
    if stored is None:
        # No settings row → no per-action config and no prompt template; an ad-hoc
        # override still applies (the user picked a model for this run).
        return (override or default), None
    prompt = await resolve_prompt_for_action(repo, action)
    if override is not None:
        return override, prompt
    provider = (
        await resolve_provider_for_action(repo, action)
        if _action_has_provider_override(stored, action)
        else default
    )
    return provider, prompt


def get_web_research() -> WebResearchPort:
    """FastAPI dependency: the free web-research adapter (NFR-01: no paid API)."""
    return make_web_research()


async def get_mail_provider(session: _SessionDep) -> MailPort:
    """FastAPI dependency: the read-only Gmail adapter from the connected account.

    Resolves the OAuth token stored by the UI connect flow (FR-02 / ADR-013, ADR-007
    read-only scope). When Gmail is not connected it fails fast with a
    :class:`~shared.errors.ConfigurationError` (mapped to 503 by ``app.main``), so
    ``POST /intake/poll`` returns a clear "connect Gmail" rather than a 500. Manual
    paste (FR-03) is always available. Tests override this seam with ``FakeMail``.
    """
    stored = await make_settings_repository(session).get()
    if stored is None or not stored.gmail_token:
        raise ConfigurationError(
            "Gmail is not connected; connect it in Settings or use paste intake"
        )
    from shared.mail.adapters.gmail import GmailMail

    return GmailMail(token_json=stored.gmail_token)


# --- FR-01: profile & goals ------------------------------------------------


def make_document_extractor() -> DocumentTextExtractor:
    return FileDocumentExtractor()


def make_profile_repository(session: AsyncSession) -> ProfileRepository:
    return SqlProfileRepository(session)


def make_goals_repository(session: AsyncSession) -> GoalsRepository:
    return SqlGoalsRepository(session)


def make_add_document(session: AsyncSession) -> AddDocument:
    return AddDocument(
        extractor=make_document_extractor(),
        documents=make_profile_repository(session),
    )


def make_list_documents(session: AsyncSession) -> ListDocuments:
    return ListDocuments(documents=make_profile_repository(session))


def make_delete_document(session: AsyncSession) -> DeleteDocument:
    return DeleteDocument(documents=make_profile_repository(session))


def make_save_goals(session: AsyncSession) -> SaveGoals:
    return SaveGoals(goals=make_goals_repository(session))


# --- FR-09/FR-10: conversation tracking ------------------------------------


def make_contact_repository(session: AsyncSession) -> ContactRepository:
    return PostgresContactRepository(session)


def make_conversation_repository(session: AsyncSession) -> ConversationRepository:
    return PostgresConversationRepository(session)


def make_message_repository(session: AsyncSession) -> MessageRepository:
    return PostgresMessageRepository(session)


def make_stage_event_repository(session: AsyncSession) -> StageEventRepository:
    return PostgresStageEventRepository(session)


def make_create_conversation(session: AsyncSession) -> CreateConversation:
    return CreateConversation(
        contacts=make_contact_repository(session),
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        stage_events=make_stage_event_repository(session),
    )


def make_append_message(session: AsyncSession) -> AppendMessage:
    return AppendMessage(
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
    )


def make_change_stage(session: AsyncSession) -> ChangeStage:
    return ChangeStage(
        conversations=make_conversation_repository(session),
        stage_events=make_stage_event_repository(session),
    )


def make_delete_conversation(session: AsyncSession) -> DeleteConversation:
    return DeleteConversation(conversations=make_conversation_repository(session))


def make_reset_history(session: AsyncSession) -> ResetHistory:
    """Wire the FR-18 reset-history operation over one request-scoped session.

    Coordinates three features — tracking conversations + contacts, the intake
    import-staging store, and the settings-row-backed mail cursor — so the whole
    wipe (and the cursor clear) commits in a single transaction. Profile, goals, and
    the settings row (keys + Gmail token) are deliberately left untouched."""
    return ResetHistory(
        conversations=make_conversation_repository(session),
        contacts=make_contact_repository(session),
        imported_emails=make_imported_email_store(session),
        cursor_store=make_mail_cursor_store(session),
    )


def make_mark_sent(session: AsyncSession) -> MarkSent:
    """Wire the FR-15 mark-sent use-case (append outbound, clear needs_response,
    advance stage)."""
    return MarkSent(
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        stage_events=make_stage_event_repository(session),
    )


def make_get_conversation_detail(session: AsyncSession) -> GetConversationDetail:
    return GetConversationDetail(
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        stage_events=make_stage_event_repository(session),
    )


def make_conversation_query(session: AsyncSession) -> ConversationQuery:
    return PostgresConversationQuery(session)


def make_list_conversations(session: AsyncSession) -> ListConversations:
    return ListConversations(query=make_conversation_query(session))


# --- FR-09: free-tagged conversation notes ---------------------------------


def make_note_repository(session: AsyncSession) -> NoteRepository:
    return PostgresNoteRepository(session)


def make_add_note(session: AsyncSession) -> AddNote:
    """Wire the FR-09 add-note use-case (single insert + best-effort ``note_added`` event).

    Bundles the note repository and the action-event recorder over the request-scoped
    session so the note and its analytics row commit in the same transaction (the recorder
    call is best-effort — a failure never fails the add, ADR-016)."""
    return AddNote(
        notes=make_note_repository(session),
        recorder=make_action_event_recorder(session),
    )


def make_delete_note(session: AsyncSession) -> DeleteNote:
    """Wire the FR-09 delete-note use-case (404 when the id is unknown)."""
    return DeleteNote(notes=make_note_repository(session))


def make_list_notes(session: AsyncSession) -> ListNotes:
    """Wire the FR-09 list-notes read (newest first)."""
    return ListNotes(notes=make_note_repository(session))


# --- FR-11: duplicate / already-contacted detection ------------------------


class FlagDuplicateSuggester:
    """Implements the tracking ``DuplicateSuggestionPort`` by writing an advisory
    ``ambiguous`` flag (ADR-003 anti-corruption seam between tracking and fit).

    A weak (fuzzy-name) FR-11 match never auto-merges — it surfaces a hint. This
    sink records that hint as a single ``ambiguous`` :class:`Flag` (severity
    ``warn``, target ``"duplicate"``) on the freshly-opened conversation, using
    ``FlagRepository.add`` so it is appended alongside any fit-pipeline flags rather
    than replacing them. The composition root owns this wiring so tracking never
    imports ``features.fit``.
    """

    def __init__(self, flags: FlagRepository) -> None:
        self._flags = flags

    async def suggest(
        self,
        *,
        conversation_id: UUID,
        matched_conversation_id: UUID,
        matched_label: str,
    ) -> None:
        await self._flags.add(
            Flag(
                conversation_id=conversation_id,
                type=FlagType.ambiguous,
                target="duplicate",
                message=(
                    f"Possible duplicate of an existing conversation with "
                    f"{matched_label}"
                ),
                severity=FlagSeverity.warn,
                dismissed=False,
            )
        )


def make_capture_message(session: AsyncSession) -> CaptureMessage:
    """Wire the FR-11 capture/dedupe use-case (attach-vs-new + fuzzy suggestion).

    Bundles the contact/conversation repos, the ``AppendMessage`` (attach path) and
    ``CreateConversation`` (new path) use-cases, and the :class:`FlagDuplicateSuggester`
    (advisory fuzzy-name suggestion), all over the request-scoped session.
    """
    suggester: DuplicateSuggestionPort = FlagDuplicateSuggester(
        make_flag_repository(session)
    )
    return CaptureMessage(
        contacts=make_contact_repository(session),
        conversations=make_conversation_repository(session),
        append_message=make_append_message(session),
        create_conversation=make_create_conversation(session),
        suggester=suggester,
    )


# --- FR-03: manual paste intake --------------------------------------------


class TrackingConversationCreator:
    """Bridges the intake feature's ``ConversationCreator`` port to the tracking
    feature's ``CaptureMessage`` use-case (ADR-003 anti-corruption seam).

    This is the *only* place ``intake`` and ``tracking`` meet: the wiring lives in the
    composition root so neither feature imports the other. It maps the intake's
    sender fields onto a tracking :class:`Contact` and delegates the attach-vs-new
    decision (FR-11) to ``CaptureMessage``, returning the resulting conversation id
    (the existing one on an email auto-attach, a new one otherwise).
    """

    def __init__(self, capture_message: CaptureMessage) -> None:
        self._capture_message = capture_message

    async def create_from_intake(
        self,
        *,
        body: str,
        channel: Channel,
        source: MessageSource,
        sender_name: str | None,
        sender_email: str | None,
        sent_at: datetime,
    ) -> UUID:
        return await self._capture_message.execute(
            contact=Contact(name=sender_name, email=sender_email),
            channel=channel,
            body=body,
            sent_at=sent_at,
            source=source,
        )


def make_ingest_paste(session: AsyncSession) -> IngestPaste:
    creator: ConversationCreator = TrackingConversationCreator(
        make_capture_message(session)
    )
    return IngestPaste(
        creator=creator, recorder=make_action_event_recorder(session)
    )


# --- FR-04: relevance gate (classifier) ------------------------------------


async def make_classify_relevance(
    session: AsyncSession, llm: LLMProvider
) -> ClassifyRelevance:
    """Wire the FR-04 / ``filter`` relevance-gate classifier (FR-14 per-action).

    The gate is a pure decision over the message body — no repository for its own data
    — but it now resolves the ``filter`` action's per-action ``provider`` + ``prompt``
    (ADR-015) from the settings row over ``session``. ``llm`` is the provider the caller
    injected (the main provider in the live poll, the cheap triage provider in the
    import-triage endpoint); it is used unless the ``filter`` action pins its own
    provider/model. ``make_poll_and_capture`` (FR-02) uses this gate to route an
    auto-captured message into a conversation or discard it.
    """
    provider, prompt = await _action_provider_and_prompt(
        session, LLMAction.filter.value, llm
    )
    return ClassifyRelevance(
        llm=provider,
        prompt_override=prompt,
        recorder=make_action_event_recorder(session),
    )


# --- FR-02: email auto-capture (poll → classify → capture/discard) ---------


async def make_poll_and_capture(
    session: AsyncSession,
    llm: LLMProvider,
    web: WebResearchPort,
    mail: MailPort,
) -> PollAndCapture:
    """Wire the FR-02 auto-capture use-case over one request-scoped session.

    Bundles the read-only mail port (injected, so tests substitute ``FakeMail``),
    the message repository (idempotency by ``external_id``), the FR-04 relevance
    gate, the FR-11 ``CaptureMessage`` (attach-vs-new), and the synchronous pipeline
    orchestrator as the ``PipelineRunner`` — its
    ``run(*, conversation_id)`` already satisfies the Protocol. The ``llm`` / ``web``
    / ``mail`` ports are passed in (not built here) so the HTTP layer injects them
    via ``Depends`` and tests override every seam. Async because the per-action gate +
    pipeline now resolve their per-action providers/prompts from the settings row
    (FR-14).
    """
    return PollAndCapture(
        mail=mail,
        messages=make_message_repository(session),
        classify=await make_classify_relevance(session, llm),
        capture=make_capture_message(session),
        runner=await make_pipeline_orchestrator(session, llm, web),
        recorder=make_action_event_recorder(session),
    )


class SettingsRowMailCursorStore:
    """Implements the intake ``MailCursorStore`` over the settings row (ADR-014).

    The Gmail sync cursor lives on the singleton ``app_settings`` row, beside the
    connected token, so a single-user install needs no separate table. This adapter
    is the composition-root seam that lets ``SyncMailbox`` (in ``intake``) persist
    the cursor without ``intake`` importing ``features.settings``. Read/write run on
    the request-scoped session, so the cursor commits in the same transaction as the
    captured messages.
    """

    def __init__(self, settings: SettingsRepository) -> None:
        self._settings = settings

    async def get(self) -> str | None:
        current = await self._settings.get()
        return current.gmail_poll_cursor if current is not None else None

    async def set(self, cursor: str | None) -> None:
        from dataclasses import replace

        current = await self._settings.get()
        if current is None:
            # No row yet: only happens if Gmail isn't connected (connect creates the
            # row), so there is nothing to resume — skip rather than create a row.
            return
        await self._settings.upsert(replace(current, gmail_poll_cursor=cursor))


def make_mail_cursor_store(session: AsyncSession) -> MailCursorStore:
    """Wire the settings-row-backed Gmail sync cursor store (FR-02 / ADR-014)."""
    return SettingsRowMailCursorStore(make_settings_repository(session))


async def make_sync_mailbox(
    session: AsyncSession,
    llm: LLMProvider,
    web: WebResearchPort,
    mail: MailPort,
) -> SyncMailbox:
    """Wire the FR-02 incremental sync (ADR-014): poll/capture + cursor persistence.

    Wraps ``make_poll_and_capture`` with the settings-row-backed ``MailCursorStore`` so
    a sync resumes from the stored cursor and advances it. All seams (``llm`` / ``web``
    / ``mail``) are injected so the HTTP layer supplies them via ``Depends`` and tests
    override every one. Async because ``make_poll_and_capture`` now resolves per-action
    providers/prompts from the settings row (FR-14).
    """
    return SyncMailbox(
        cursor_store=make_mail_cursor_store(session),
        poll=await make_poll_and_capture(session, llm, web, mail),
    )


def get_sync_progress_store() -> SyncProgressStore:
    """FastAPI dependency: the process-local Gmail sync-progress store (FR-02 / ADR-014).

    A composition-provided SINGLETON (the module-level ``sync_progress_store``), so the
    background sync started by ``POST /intake/sync/start`` and the
    ``GET /intake/sync/progress`` endpoint share one in-memory instance. Process-local by
    design — fine for this single-user, locally-run app (ADR-010). Injectable like
    ``get_pull_progress_store`` so integration tests can override it.
    """
    return sync_progress_store


# --- FR-02 / ADR-014: staged Gmail history import (load → triage → analyze) -


def make_imported_email_store(session: AsyncSession) -> ImportedEmailStore:
    return PostgresImportedEmailRepository(session)


def make_load_gmail_batch(session: AsyncSession, mail: MailPort) -> LoadGmailBatch:
    """Wire Stage 1 (Load): page Gmail → store raw rows. ``mail`` is injected."""
    return LoadGmailBatch(mail=mail, store=make_imported_email_store(session))


async def make_triage_imported_batch(
    session: AsyncSession, llm: LLMProvider
) -> TriageImportedBatch:
    """Wire Stage 2 (Triage): classify pending rows; ``llm`` powers the FR-04 gate.

    Async so the ``filter`` gate resolves its per-action provider/prompt (FR-14).
    """
    return TriageImportedBatch(
        store=make_imported_email_store(session),
        classify=await make_classify_relevance(session, llm),
        cursor_store=make_mail_cursor_store(session),
    )


async def make_analyze_imported_batch(
    session: AsyncSession, llm: LLMProvider
) -> AnalyzeImportedBatch:
    """Wire Stage 3 (Consolidate): decompose each relevant thread into a chat
    conversation and run extraction only — no research/draft (those are on-demand).

    Async so the ``extract`` step resolves its per-action provider + prompt (FR-14).
    """
    return AnalyzeImportedBatch(
        store=make_imported_email_store(session),
        messages=make_message_repository(session),
        capture=make_capture_message(session),
        append_message=make_append_message(session),
        extract=await make_extract_opportunity(session, llm),
        cursor_store=make_mail_cursor_store(session),
        recorder=make_action_event_recorder(session),
    )


def make_get_import_status(session: AsyncSession) -> GetImportStatus:
    return GetImportStatus(store=make_imported_email_store(session))


# --- FR-05: structured extraction ------------------------------------------


def make_extraction_repository(session: AsyncSession) -> ExtractionRepository:
    return PostgresExtractionRepository(session)


def make_dedupe_conversations(session: AsyncSession) -> DedupeConversations:
    """Wire the FR-11 identity-merge dedupe over the tracking + extraction repos."""
    return DedupeConversations(
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        contacts=make_contact_repository(session),
        extractions=make_extraction_repository(session),
    )


async def make_extract_opportunity(
    session: AsyncSession, llm: LLMProvider, *, override: LLMProvider | None = None
) -> ExtractOpportunity:
    """Wire the FR-05 ``extract`` action with its per-action provider + prompt (FR-14).

    ``llm`` is the injected global-default provider (overridden by tests); the
    ``extract`` action keeps it unless it pins its own provider/model, and its
    prompt-override template (if any) is resolved from the settings row. Shared by the
    pipeline and the staged-import analyze stage so both honour the same per-action config.
    An ``override`` (the ad-hoc reanalyze-with-model-X dropdown) wins over that config.
    """
    provider, prompt = await _action_provider_and_prompt(
        session, LLMAction.extract.value, llm, override=override
    )
    return ExtractOpportunity(
        provider,
        make_extraction_repository(session),
        prompt_override=prompt,
        recorder=make_action_event_recorder(session),
    )


def make_edit_extraction(session: AsyncSession) -> EditExtraction:
    # ExtractOpportunity (the LLM run) is wired by the orchestrator in a later
    # increment; this increment exposes only the user-edit use-case over HTTP.
    return EditExtraction(extractions=make_extraction_repository(session))


# --- FR-06: company + position research brief ------------------------------


def make_web_research() -> WebResearchPort:
    """Wire the free web-research adapter (FR-06 / NFR-01: no paid web API)."""
    return HttpxWebResearch()


def make_research_brief_repository(
    session: AsyncSession,
) -> ResearchBriefRepository:
    return PostgresResearchBriefRepository(session)


def make_edit_brief(session: AsyncSession) -> EditBrief:
    """Wire the FR-06 editable-brief use-case (store the user's brief corrections)."""
    return EditBrief(briefs=make_research_brief_repository(session))


async def make_build_brief(
    session: AsyncSession,
    llm: LLMProvider,
    web: WebResearchPort,
    *,
    override: LLMProvider | None = None,
) -> BuildBrief:
    """Wire the FR-06 ``research`` action with its per-action provider + prompt (FR-14).

    ``llm`` is the injected global-default provider (overridden by tests); ``research``
    keeps it unless it pins its own provider/model, and its prompt-override template (if
    any) is resolved from the settings row. Shared by the pipeline and on-demand
    research so both honour the same per-action config. An ``override`` (the ad-hoc
    research-with-model-X dropdown) wins over that config. ``web`` is the free
    research adapter, unchanged.
    """
    provider, prompt = await _action_provider_and_prompt(
        session, LLMAction.research.value, llm, override=override
    )
    return BuildBrief(
        provider,
        web,
        make_research_brief_repository(session),
        prompt_override=prompt,
        recorder=make_action_event_recorder(session),
    )


# BuildBrief (the research run combining the LLM + web) is driven by the
# orchestrator in a later increment; this increment exposes only the read +
# edit endpoints over HTTP, so the use-case is intentionally not wired here.


# --- SET-1: runtime, UI-configurable LLM settings -------------------------


def make_settings_repository(session: AsyncSession) -> SettingsRepository:
    return PostgresSettingsRepository(session)


def make_get_settings(session: AsyncSession) -> GetSettings:
    return GetSettings(settings=make_settings_repository(session))


def make_update_settings(session: AsyncSession) -> UpdateSettings:
    return UpdateSettings(settings=make_settings_repository(session))


def make_test_connection(session: AsyncSession) -> TestConnection:
    """Wire the SET-1 connection probe over the request-scoped settings repo."""
    return TestConnection(settings=make_settings_repository(session))


def make_clear_api_key(session: AsyncSession) -> ClearApiKey:
    """Wire the FR-18 clear-stored-key use-case over the request-scoped settings repo."""
    return ClearApiKey(settings=make_settings_repository(session))


def get_model_catalog() -> ModelCatalog:
    """FastAPI dependency: the live model-catalog adapter (SET-2 dropdown + pull).

    Returns the httpx adapter that lists provider models (Ollama ``/api/tags``,
    Anthropic / Gemini model APIs) and pulls Ollama models. It is an injectable
    seam — like ``get_llm_provider`` / ``get_web_research`` — so integration tests
    override it with an in-memory fake and never touch the network.
    """
    return HttpxModelCatalog()


def make_list_models(session: AsyncSession, catalog: ModelCatalog) -> ListModels:
    """Wire the SET-2 model-list use-case over the request-scoped settings repo."""
    return ListModels(settings=make_settings_repository(session), catalog=catalog)


def make_pull_model(session: AsyncSession, catalog: ModelCatalog) -> PullModel:
    """Wire the SET-2 Ollama model-pull use-case over the settings repo.

    The old BLOCKING pull (held the request until the download finished). Kept for
    now though unused — the endpoint now wires ``make_start_pull_model`` for the
    background-pull + progress-polling flow.
    """
    return PullModel(settings=make_settings_repository(session), catalog=catalog)


def get_pull_progress_store() -> PullProgressStore:
    """FastAPI dependency: the process-local Ollama pull-progress store (SET-2).

    A composition-provided SINGLETON (the module-level ``pull_progress_store``), so
    the background pull started by ``make_start_pull_model`` and the
    ``GET /settings/ollama/pull/progress`` endpoint share one in-memory instance.
    Process-local by design — fine for this single-user, locally-run app (ADR-010).
    Injectable like ``get_model_catalog`` so integration tests can override it.
    """
    return pull_progress_store


def make_start_pull_model(
    session: AsyncSession, catalog: ModelCatalog
) -> StartPullModel:
    """Wire the SET-2 background Ollama model-pull use-case (FR-14).

    Replaces the blocking pull: kicks the download off on a background task and
    returns immediately, writing progress to the shared ``PullProgressStore``
    singleton so the poll endpoint can report it. Bundles the settings repo (for
    the base URL), the injected catalog, and the progress-store singleton.
    """
    return StartPullModel(
        settings=make_settings_repository(session),
        catalog=catalog,
        store=get_pull_progress_store(),
    )


def make_remove_model(session: AsyncSession, catalog: ModelCatalog) -> RemoveModel:
    """Wire the FR-18 Ollama model-remove use-case (the mirror of pull) over the repo."""
    return RemoveModel(settings=make_settings_repository(session), catalog=catalog)


def make_search_ollama_catalog() -> SearchOllamaCatalog:
    """Wire the SET-2 curated Ollama catalog search (pure — no session/deps)."""
    return SearchOllamaCatalog()


# --- FR-02: UI-driven Gmail OAuth connect (ADR-013) ------------------------


@dataclass(frozen=True, slots=True)
class GmailOAuthConfig:
    """The env-configured Gmail OAuth client + redirect (FR-02 / ADR-013)."""

    client_id: str | None
    client_secret: str | None
    redirect_uri: str
    web_origin: str


def get_gmail_oauth_config() -> GmailOAuthConfig:
    """FastAPI dependency: the OAuth client configured once via the environment.

    The client lives in env (``GMAIL_OAUTH_CLIENT_ID`` / ``_SECRET``), so the UI is
    a pure "Connect Gmail" button. Injectable so integration tests supply a test
    client without setting real env vars.
    """
    from app.settings import get_settings

    s = get_settings()
    return GmailOAuthConfig(
        client_id=s.gmail_oauth_client_id,
        client_secret=s.gmail_oauth_client_secret,
        redirect_uri=s.gmail_oauth_redirect_uri,
        web_origin=s.web_origin,
    )


def get_gmail_oauth_flow() -> GmailOAuthFlow:
    """FastAPI dependency: the Google OAuth flow adapter (FR-02 Gmail connect).

    Injectable like the other seams so integration tests override it with an
    in-memory fake and never talk to Google.
    """
    return GoogleGmailOAuthFlow()


def make_start_gmail_auth(flow: GmailOAuthFlow) -> StartGmailAuth:
    return StartGmailAuth(flow=flow)


def make_complete_gmail_oauth(
    session: AsyncSession, flow: GmailOAuthFlow
) -> CompleteGmailOAuth:
    return CompleteGmailOAuth(settings=make_settings_repository(session), flow=flow)


def make_disconnect_gmail(session: AsyncSession) -> DisconnectGmail:
    return DisconnectGmail(settings=make_settings_repository(session))


def get_ollama_engine() -> OllamaEngine:
    """FastAPI dependency: the Docker-backed Ollama engine control (SET-2 Start).

    Returns the adapter that boots the bundled Ollama container via the mounted
    Docker socket. Injectable like ``get_model_catalog`` so integration tests
    override it with an in-memory fake and never touch Docker.
    """
    return DockerOllamaEngine()


def make_start_ollama(
    session: AsyncSession, engine: OllamaEngine, catalog: ModelCatalog
) -> StartOllama:
    """Wire the SET-2 Start-Ollama use-case (engine + readiness probe + device).

    The settings repo (over the request-scoped session) lets the use-case read the
    persisted ``ollama_device`` so the engine boots on the chosen GPU/CPU device.
    """
    return StartOllama(
        engine=engine,
        catalog=catalog,
        settings=make_settings_repository(session),
    )


# --- FR-07: tailored reply draft -------------------------------------------


def make_draft_repository(session: AsyncSession) -> DraftRepository:
    return PostgresDraftRepository(session)


def make_edit_draft(session: AsyncSession) -> EditDraft:
    """Wire the FR-15 draft-edit use-case (store the user's inline revision)."""
    return EditDraft(make_draft_repository(session))


async def make_generate_draft(
    session: AsyncSession, llm: LLMProvider, *, override: LLMProvider | None = None
) -> GenerateDraft:
    """Wire the FR-07 ``draft`` action with its per-action provider + prompt (FR-14).

    ``llm`` is the injected global-default provider (overridden by tests); ``draft``
    keeps it unless it pins its own provider/model, and its prompt-override template (if
    any) is resolved from the settings row. Shared by the pipeline and the regenerate
    flow so both honour the same per-action config. An ``override`` (the ad-hoc
    regenerate-with-model-X dropdown) wins over that config.
    """
    provider, prompt = await _action_provider_and_prompt(
        session, LLMAction.draft.value, llm, override=override
    )
    return GenerateDraft(
        provider,
        make_draft_repository(session),
        prompt_override=prompt,
        recorder=make_action_event_recorder(session),
    )


# --- FR-08: fit/gap/confidence flags ---------------------------------------


def make_flag_repository(session: AsyncSession) -> FlagRepository:
    return PostgresFlagRepository(session)


def make_compute_flags(session: AsyncSession) -> ComputeFlags:
    return ComputeFlags(flags=make_flag_repository(session))


def make_update_flag(session: AsyncSession) -> UpdateFlag:
    return UpdateFlag(flags=make_flag_repository(session))


def make_add_flag(session: AsyncSession) -> AddManualFlag:
    """Wire the RW-1 manual add-flag use-case (single insert, leaves others intact)."""
    return AddManualFlag(flags=make_flag_repository(session))


# --- FR-13: analytics & before/after metrics -------------------------------


def make_action_event_recorder(session: AsyncSession) -> ActionEventRecorder:
    """Wire the FR-13 / ADR-016 action-event recorder over the request-scoped session.

    The WRITE seam every value-bearing action emits through (one ``action_event`` row per
    action, weighted later by the per-action baseline map). It shares the request session
    so each event commits in the SAME transaction as the action that produced it. The
    use-cases wrap each ``record`` call best-effort so a recorder failure never breaks the
    user action (ADR-016); the in-memory ``FakeActionEventRecorder`` substitutes it in unit
    tests.
    """
    return PostgresActionEventRecorder(session)


def make_analytics_query(session: AsyncSession) -> AnalyticsQuery:
    return PostgresAnalyticsQuery(session)


def make_compute_analytics(session: AsyncSession) -> ComputeAnalytics:
    """Wire the FR-13 metrics use-case with the per-action before/after baseline map.

    The active map (documented FR-13 defaults + any env override) comes from config so
    the per-action weighted time-saved sum stays transparent and editable (ADR-016); it
    is injected like the old constants. The map is surfaced on the response so the chart
    can render the editable baselines alongside the figure.
    """
    from app.settings import get_settings

    settings = get_settings()
    return ComputeAnalytics(
        query=make_analytics_query(session),
        baselines=settings.resolved_action_baselines(),
    )


# --- ADR-006: per-message pipeline orchestrator (background, asynchronous) --


async def make_pipeline_orchestrator(
    session: AsyncSession,
    llm: LLMProvider,
    web: WebResearchPort,
    *,
    override: LLMProvider | None = None,
) -> PipelineOrchestrator:
    """Wire the per-message pipeline (extract → research → draft) over one session.

    The ``llm`` and ``web`` ports are passed in (not built here) so the caller controls
    the seams: the ADR-006 background runner (``orchestrator.background``) resolves them
    from its own FRESH session and passes them here, the FR-02 poll passes the request
    ones, and tests can substitute fakes at those seams. Each of the three AI stages
    (``extract`` / ``research`` / ``draft``) resolves its OWN per-action provider +
    prompt (FR-14 / ADR-015) from the settings row, falling back to the injected ``llm``
    when it pins none — so with an empty ``llm_action_config`` all three share the one
    injected provider exactly as before (the scripted ``FakeLLM`` ordering in the tests
    is preserved). ``override`` is the ad-hoc "reanalyze with model X" dropdown (FR-14):
    when present it runs the WHOLE pass — every AI stage, including stage classification
    — on that one model, winning over any per-action config. Everything else — the repos
    and the use-cases — is built on the passed-in session so the whole pipeline shares
    ONE transaction (a degraded stage leaves the already-persisted conversation +
    message intact, NFR-04).
    """
    return PipelineOrchestrator(
        messages=make_message_repository(session),
        profiles=make_profile_repository(session),
        goals=make_goals_repository(session),
        extract=await make_extract_opportunity(session, llm, override=override),
        build_brief=await make_build_brief(session, llm, web, override=override),
        generate_draft=await make_generate_draft(session, llm, override=override),
        compute_flags=make_compute_flags(session),
        classify_stage=make_classify_stage(session, override or llm),
        conversations=make_conversation_repository(session),
    )


def make_classify_stage(session: AsyncSession, llm: LLMProvider) -> ClassifyStage:
    """Wire the FR-10 thread stage classifier over one session.

    Reads the verbatim thread and advances the conversation's stage off the ``new``
    default to whatever the messages support (interview, offer, ...). Uses the injected
    base ``llm`` (the dashboard-selected provider the background runner already resolved)
    — stage classification has no per-action override; one provider is enough.
    """
    return ClassifyStage(
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        stage_events=make_stage_event_repository(session),
        llm=llm,
    )


async def make_run_research(
    session: AsyncSession,
    llm: LLMProvider,
    web: WebResearchPort,
    *,
    override: LLMProvider | None = None,
) -> RunResearch:
    """Wire the on-demand company-research flow (FR-06), separate from the import.

    Reuses the conversation's existing extraction (no re-extract, no draft) and runs
    ``BuildBrief`` with the ``research`` action's per-action provider/prompt (FR-14).
    The ``llm`` / ``web`` ports are injected so the HTTP layer supplies them via
    ``Depends`` and tests substitute fakes. An ``override`` (the ad-hoc
    research-with-model-X dropdown) wins over the per-action config for this run.
    """
    return RunResearch(
        extractions=make_extraction_repository(session),
        profiles=make_profile_repository(session),
        goals=make_goals_repository(session),
        build_brief=await make_build_brief(session, llm, web, override=override),
    )


async def make_regenerate_draft_flow(
    session: AsyncSession,
    llm: LLMProvider,
    *,
    override: LLMProvider | None = None,
) -> RegenerateDraftFlow:
    """Wire the FR-07 tone-regenerate flow used by the FR-15 draft-review UI.

    The ``llm`` port is passed in (not built here) so the HTTP layer injects it via
    ``Depends(get_llm_provider)`` and tests substitute a scripted ``FakeLLM`` at
    that seam. The ``GenerateDraft`` use-case resolves the ``draft`` action's per-action
    provider + prompt (FR-14); an ``override`` (the ad-hoc regenerate-with-model-X
    dropdown) wins over that config. The profile, extraction and brief repositories are
    built on the request-scoped session so the new draft is persisted in the same
    transaction.
    """
    return RegenerateDraftFlow(
        profiles=make_profile_repository(session),
        extractions=make_extraction_repository(session),
        briefs=make_research_brief_repository(session),
        conversations=make_conversation_repository(session),
        messages=make_message_repository(session),
        generate_draft=await make_generate_draft(session, llm, override=override),
    )


# --- FR-19 / ADR-015: AI-assisted conversation editing (the ``ai_edit`` action) -----


async def make_propose_ai_edit(
    session: AsyncSession, llm: LLMProvider
) -> ProposeAiEdit:
    """Wire the FR-19 propose use-case (grounded structured patch, or a refusal).

    Spans several features for GROUNDING only — the conversation + linked contact, the
    recent thread, the active research brief, and the owner's profile/goals — plus the
    ``LLMProvider``. It depends on **read** ports only (no write path), so by
    construction it persists nothing. The ``llm`` is passed in (not built here) so the
    HTTP layer injects it via ``Depends(get_llm_provider)`` and tests substitute a
    scripted ``FakeLLM`` at that seam. The ``ai_edit`` action resolves its OWN
    per-action provider + prompt (FR-14 / ADR-015) from the settings row, keeping the
    injected ``llm`` when it pins none.
    """
    provider, prompt = await _action_provider_and_prompt(
        session, LLMAction.ai_edit.value, llm
    )
    return ProposeAiEdit(
        llm=provider,
        conversations=make_conversation_repository(session),
        contacts=make_contact_repository(session),
        messages=make_message_repository(session),
        briefs=make_research_brief_repository(session),
        profiles=make_profile_repository(session),
        goals=make_goals_repository(session),
        prompt_override=prompt,
    )


def make_apply_ai_edit(session: AsyncSession) -> ApplyAiEdit:
    """Wire the FR-19 apply use-case (persist a CONFIRMED patch).

    Routes each confirmed op to the EXISTING write use-cases — ``EditBrief`` (FR-06),
    ``AppendMessage`` (FR-09), ``ChangeStage`` (FR-10), and the conversation/contact
    repositories for the whitelisted scalar fields — all built on the request-scoped
    session so the whole patch commits in one transaction. No LLM seam: apply just
    replays the already-previewed change, never re-generating it.
    """
    return ApplyAiEdit(
        conversations=make_conversation_repository(session),
        contacts=make_contact_repository(session),
        edit_brief=make_edit_brief(session),
        append_message=make_append_message(session),
        change_stage=make_change_stage(session),
        recorder=make_action_event_recorder(session),
    )
