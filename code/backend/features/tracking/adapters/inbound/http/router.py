"""HTTP router for the FR-09/FR-10 conversation tracking API (ADR-003 inbound adapter).

Thin transport layer: it reads the request, resolves use-cases/repos from the
composition root (passing the request-scoped ``AsyncSession`` from ``get_session``),
and maps domain objects to response DTOs. Domain/boundary errors
(``ValidationError`` → 422, ``NotFoundError`` → 404) are raised and translated by the
handlers registered in ``app.main`` — the router stays free of HTTP status plumbing.
"""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.composition import (
    make_action_event_recorder,
    make_add_note,
    make_append_message,
    make_change_stage,
    make_conversation_repository,
    make_delete_conversation,
    make_delete_note,
    make_get_conversation_detail,
    make_list_conversations,
    make_list_notes,
    make_mark_sent,
)
from features.tracking.adapters.inbound.http.schemas import (
    AddMessageRequest,
    AddNoteRequest,
    AnalysisStatusResponse,
    ConversationDetailResponse,
    ConversationListItemResponse,
    ConversationPatchRequest,
    ConversationResponse,
    MessageResponse,
    NoteResponse,
    PagedConversationsResponse,
    SendRequest,
    StageEventResponse,
)
from features.tracking.domain.models import (
    Conversation,
    ConversationDetail,
    ConversationFilters,
    ConversationListItem,
    Message,
    Note,
    PagedConversations,
    StageEvent,
)
from shared.analytics.recording import record_action_safely
from shared.db.engine import get_session
from shared.db.enums import (
    ActionEventType,
    Channel,
    ConversationStage,
    ConversationStatus,
    Direction,
    FlagVerdict,
    MessageSource,
)
from shared.errors import NotFoundError

router = APIRouter(tags=["tracking"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _conversation_response(conversation: Conversation) -> ConversationResponse:
    assert conversation.id is not None  # set by the repository on persist
    assert conversation.contact_id is not None
    assert conversation.direction is not None
    assert conversation.status is not None
    assert conversation.stage is not None
    assert conversation.needs_response is not None
    return ConversationResponse(
        id=conversation.id,
        contact_id=conversation.contact_id,
        hiring_company=conversation.hiring_company,
        role_title=conversation.role_title,
        channel=conversation.channel,
        direction=conversation.direction,
        status=conversation.status,
        stage=conversation.stage,
        outcome=conversation.outcome,
        needs_response=conversation.needs_response,
        analysis_status=conversation.analysis_status,
        next_action=conversation.next_action,
        notes=conversation.notes,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _message_response(message: Message) -> MessageResponse:
    assert message.id is not None
    return MessageResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        direction=message.direction,
        channel=message.channel,
        body=message.body,
        source=message.source,
        sent_at=message.sent_at,
        external_id=message.external_id,
        ingested_at=message.ingested_at,
    )


def _note_response(note: Note) -> NoteResponse:
    assert note.id is not None  # set by the repository on persist
    return NoteResponse(
        id=note.id,
        conversation_id=note.conversation_id,
        body=note.body,
        tags=note.tags,
        created_at=note.created_at,
    )


def _stage_event_response(event: StageEvent) -> StageEventResponse:
    assert event.id is not None
    return StageEventResponse(
        id=event.id,
        conversation_id=event.conversation_id,
        from_stage=event.from_stage,
        to_stage=event.to_stage,
        at=event.at,
    )


def _detail_response(detail: ConversationDetail) -> ConversationDetailResponse:
    return ConversationDetailResponse(
        conversation=_conversation_response(detail.conversation),
        messages=[_message_response(m) for m in detail.messages],
        stage_events=[_stage_event_response(e) for e in detail.stage_events],
    )


def _list_item_response(item: ConversationListItem) -> ConversationListItemResponse:
    return ConversationListItemResponse(
        id=item.id,
        hiring_company=item.hiring_company,
        role_title=item.role_title,
        channel=item.channel,
        direction=item.direction,
        status=item.status,
        stage=item.stage,
        needs_response=item.needs_response,
        updated_at=item.updated_at,
        analysis_status=item.analysis_status,
        last_message_at=item.last_message_at,
        summary=item.summary,
        goal_fit=item.goal_fit,
    )


def _paged_response(paged: PagedConversations) -> PagedConversationsResponse:
    return PagedConversationsResponse(
        items=[_list_item_response(i) for i in paged.items],
        total=paged.total,
        page=paged.page,
        page_size=paged.page_size,
    )


# Registered BEFORE the ``/conversations/{conversation_id}`` routes so the literal
# ``/conversations`` collection path is matched first and never captured as an id.
@router.get("/conversations", response_model=PagedConversationsResponse)
async def list_conversations(
    session: SessionDep,
    stage: Annotated[ConversationStage | None, Query()] = None,
    company: Annotated[str | None, Query()] = None,
    channel: Annotated[Channel | None, Query()] = None,
    status: Annotated[ConversationStatus | None, Query()] = None,
    needs_response: Annotated[bool | None, Query()] = None,
    direction: Annotated[Direction | None, Query()] = None,
    goal_fit: Annotated[FlagVerdict | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PagedConversationsResponse:
    """List pipeline conversations for the FR-12 dashboard.

    All filters combine with AND (``company`` is a case-insensitive substring match
    on the hiring company; the rest exact). Default sort is needs-response first,
    then most-recent activity. Results are paginated (``page``/``page_size``)."""
    filters = ConversationFilters(
        stage=stage,
        company=company,
        channel=channel,
        status=status,
        needs_response=needs_response,
        direction=direction,
        goal_fit=goal_fit,
        page=page,
        page_size=page_size,
    )
    paged = await make_list_conversations(session).execute(filters)
    return _paged_response(paged)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: UUID,
    session: SessionDep,
) -> ConversationDetailResponse:
    """Return a conversation with its verbatim thread and stage history (404 if missing)."""
    detail = await make_get_conversation_detail(session).execute(conversation_id)
    return _detail_response(detail)


# Distinct sub-path, so it never collides with the ``/conversations/{id}`` detail route.
@router.get(
    "/conversations/{conversation_id}/analysis-status",
    response_model=AnalysisStatusResponse,
)
async def get_analysis_status(
    conversation_id: UUID,
    session: SessionDep,
) -> AnalysisStatusResponse:
    """Return just the conversation's async-pipeline status for cheap polling (ADR-006).

    Backs the UI ``AnalysisStatusWatcher`` (~2s poll): a tiny ``{status}`` payload so a
    live-updating list/detail never refetches the whole conversation. 404 (via the
    shared ``NotFoundError`` handler) when the conversation does not exist."""
    conversation = await make_conversation_repository(session).get(conversation_id)
    if conversation is None:
        raise NotFoundError(f"Conversation {conversation_id} does not exist")
    return AnalysisStatusResponse(status=conversation.analysis_status)


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
async def patch_conversation(
    conversation_id: UUID,
    body: ConversationPatchRequest,
    session: SessionDep,
) -> ConversationResponse:
    """Update a conversation. When ``stage`` is present a stage transition is
    recorded (closing without an outcome → 422). ``status``/``notes``/``next_action``
    are applied directly. 404 when the conversation does not exist."""
    conversations = make_conversation_repository(session)

    conversation = await conversations.get(conversation_id)
    if conversation is None:
        raise NotFoundError(f"Conversation {conversation_id} does not exist")

    # A stage change is its own append-only transition (writes a stage_event and may
    # raise ValidationError→422 when closing without an outcome).
    if body.stage is not None:
        conversation = await make_change_stage(session).execute(
            conversation_id=conversation_id,
            to_stage=body.stage,
            outcome=body.outcome,
        )

    # Apply the plain field updates (no stage_event) when any are present.
    if body.status is not None or body.notes is not None or body.next_action is not None:
        conversation = await conversations.update(
            replace(
                conversation,
                status=body.status if body.status is not None else conversation.status,
                notes=body.notes if body.notes is not None else conversation.notes,
                next_action=body.next_action
                if body.next_action is not None
                else conversation.next_action,
            )
        )

    # A note saved on the conversation is a ``note_added`` value event (FR-13). Recorded
    # only when ``notes`` was actually part of this PATCH (a status/next_action edit is
    # not a note). The action moment is the event date (no source date for a note).
    # Best-effort — a recorder failure never fails the edit (ADR-016).
    if body.notes is not None:
        await record_action_safely(
            make_action_event_recorder(session),
            ActionEventType.note_added,
            occurred_at=datetime.now(UTC),
            conversation_id=conversation_id,
        )

    return _conversation_response(conversation)


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID,
    session: SessionDep,
) -> Response:
    """Delete a conversation and all its child records (FR-18).

    The DB cascade (migration 0009) removes its messages, extraction, brief, drafts,
    flags, and stage events; the contact is kept and the import-staging row is unlinked
    (so a re-sync does not re-import a deleted thread). 404 when it does not exist."""
    await make_delete_conversation(session).execute(conversation_id)
    return Response(status_code=204)


@router.post(
    "/conversations/{conversation_id}/send",
    response_model=ConversationResponse,
)
async def send_conversation(
    conversation_id: UUID,
    body: SendRequest,
    session: SessionDep,
) -> ConversationResponse:
    """Mark the user's reply as sent (FR-15).

    Appends the verbatim ``final_body`` as an outbound message, clears
    ``needs_response``, and advances the stage new/researching → replied. The app
    never transmits anything itself. Idempotent: re-sending the same body does not
    duplicate the outbound message. 404 when the conversation does not exist."""
    conversation = await make_mark_sent(session).execute(
        conversation_id=conversation_id, final_body=body.final_body
    )
    return _conversation_response(conversation)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
)
async def add_message(
    conversation_id: UUID,
    body: AddMessageRequest,
    session: SessionDep,
) -> MessageResponse:
    """Manually add a message to a conversation's thread (FR-09).

    Records a reply the user sent off-app (``outbound``) or one that arrived
    outside auto-capture (``inbound``). The message is stored verbatim with
    ``source = manual`` and ``needs_response`` is recomputed from the full thread
    (an outbound reply clears it; a later inbound re-raises it). ``channel``
    defaults to the conversation's channel and ``sent_at`` to now. 404 when the
    conversation does not exist; an empty body is rejected as 422 by the schema."""
    conversation = await make_conversation_repository(session).get(conversation_id)
    if conversation is None:
        raise NotFoundError(f"Conversation {conversation_id} does not exist")

    sent_at = body.sent_at or datetime.now(UTC)
    message = await make_append_message(session).execute(
        conversation_id=conversation_id,
        body=body.body,
        direction=body.direction,
        channel=body.channel if body.channel is not None else conversation.channel,
        source=MessageSource.manual,
        sent_at=sent_at,
    )
    # A manually added message is a ``message_added`` value event, bucketed on the
    # message's source date (``sent_at``), not insert time. Best-effort — a recorder
    # failure never fails the append (FR-13 / ADR-016).
    await record_action_safely(
        make_action_event_recorder(session),
        ActionEventType.message_added,
        occurred_at=sent_at,
        conversation_id=conversation_id,
    )
    return _message_response(message)


@router.get(
    "/conversations/{conversation_id}/notes",
    response_model=list[NoteResponse],
)
async def get_notes(
    conversation_id: UUID,
    session: SessionDep,
) -> list[NoteResponse]:
    """Return the conversation's free-tagged notes, newest first (``[]`` when none)."""
    notes = await make_list_notes(session).execute(conversation_id)
    return [_note_response(note) for note in notes]


@router.post(
    "/conversations/{conversation_id}/notes",
    response_model=NoteResponse,
)
async def add_note(
    conversation_id: UUID,
    body: AddNoteRequest,
    session: SessionDep,
) -> NoteResponse:
    """Add a free-tagged note to the conversation (FR-09).

    The note is stored verbatim with its chip tags, and a ``note_added`` value event is
    recorded best-effort (FR-13). A blank/whitespace-only body is rejected as 422 (by the
    schema's ``min_length`` and the use-case guard)."""
    note = await make_add_note(session).execute(
        conversation_id=conversation_id,
        body=body.body,
        tags=body.tags,
    )
    return _note_response(note)


@router.delete("/notes/{note_id}", status_code=204)
async def delete_note(
    note_id: UUID,
    session: SessionDep,
) -> Response:
    """Delete a conversation note by id. 404 when no note has that id."""
    await make_delete_note(session).execute(note_id)
    return Response(status_code=204)
