"""ResetHistory — wipe all captured data for a clean slate (FR-18, op 2).

The "Reset history" data-management operation: delete **every** conversation
(their messages / extraction / brief / drafts / flags / stage-events cascade in
the DB), **every** contact, and **every** staged ``imported_email`` row, then clear
the Gmail **poll cursor** so the dashboard returns to the import-history prompt
([[FR-02]] / [[ADR-014]]).

It deliberately **preserves identity & config**: the owner **profile** and
**goals** ([[FR-01]]) and the whole ``app_settings`` row — provider/model, stored
keys, and the Gmail **token** — are never touched. After a reset ``GET /settings``
still reports ``gmail_connected=true`` (the token is kept) but
``gmail_backfilled=false`` (the cursor was cleared), so the account stays connected
and a fresh re-import is one click away.

Deletion **order matters**: conversations first (so their children cascade and the
import-staging FK is unlinked), then contacts (``conversations.contact_id`` has no
cascade, so a referenced contact cannot be deleted while a conversation still points
at it). Staging rows and the cursor are independent. The operation is **idempotent**
— running it on an already-empty install is a harmless no-op.

It lives in the orchestrator layer because it coordinates several features
(tracking conversations + contacts, the intake import-staging store, and the intake
mail-cursor store), like the pipeline; the composition root wires the concrete
Postgres adapters so no feature imports another.
"""

from dataclasses import dataclass

from features.intake.application.ports.outbound import (
    ImportedEmailStore,
    MailCursorStore,
)
from features.tracking.application.ports.outbound import (
    ContactRepository,
    ConversationRepository,
)


@dataclass(frozen=True, slots=True)
class ResetCounts:
    """How many rows each reset removed (FR-18) — surfaced so the UI can confirm.

    ``conversations`` counts only the conversation rows (their cascaded children are
    not separately tallied); ``contacts`` and ``imported_emails`` count those tables.
    """

    conversations: int
    contacts: int
    imported_emails: int


class ResetHistory:
    """Delete all conversations, contacts, and import-staging; clear the poll cursor."""

    def __init__(
        self,
        conversations: ConversationRepository,
        contacts: ContactRepository,
        imported_emails: ImportedEmailStore,
        cursor_store: MailCursorStore,
    ) -> None:
        self._conversations = conversations
        self._contacts = contacts
        self._imported_emails = imported_emails
        self._cursor_store = cursor_store

    async def execute(self) -> ResetCounts:
        # Conversations FIRST: the DB cascade removes their children and unlinks the
        # import-staging FK; only then can contacts go (no cascade on contact_id).
        conversation_count = await self._conversations.delete_all()
        contact_count = await self._contacts.delete_all()
        imported_count = await self._imported_emails.delete_all()
        # Back to the import-history prompt without disconnecting Gmail (token kept).
        await self._cursor_store.set(None)
        return ResetCounts(
            conversations=conversation_count,
            contacts=contact_count,
            imported_emails=imported_count,
        )
