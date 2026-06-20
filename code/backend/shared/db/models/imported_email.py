"""Gmail history-import staging table (FR-02 / ADR-014).

A raw landing zone for messages pulled by the staged history import, BEFORE any
conversation is created. The three import stages move a row through ``status``:
``pending`` (loaded raw, no AI) → ``relevant`` / ``not_relevant`` (triaged by the
FR-04 gate) → ``analyzed`` (relevant + deep pipeline run, promoted to a
conversation). Keeping the raw mail here decouples the stages, makes a partial
import resumable, and gives the dedup set future syncs check against (by
``external_id``). It holds verbatim mail content — local-only, never echoed over
the API ([[NFR-02]]).
"""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import ImportStatus
from shared.db.models._types import pg_enum, ts_now, uuid_pk


class ImportedEmail(Base):
    """One raw Gmail message staged for the import pipeline (FR-02 / ADR-014)."""

    __tablename__ = "imported_email"

    id: Mapped[uuid.UUID] = uuid_pk()
    external_id: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    from_address: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    subject: Mapped[str | None] = mapped_column(sa.String(998))
    # A short flattened preview used for the cheap triage step (not the full thread).
    body: Mapped[str] = mapped_column(sa.Text, nullable=False)
    # JSON array of the thread's decomposed, directioned messages (FR-09 chat) —
    # consolidated into real ``message`` rows in Stage 3.
    thread_json: Mapped[str | None] = mapped_column(sa.Text)
    received_at: Mapped[datetime] = mapped_column(
        sa.TIMESTAMP(timezone=True), nullable=False
    )
    status: Mapped[ImportStatus] = mapped_column(
        pg_enum(ImportStatus, "import_status"),
        nullable=False,
        server_default=ImportStatus.pending.value,
    )
    # Set when Stage 3 promotes a relevant row to a tracked conversation. ON DELETE
    # SET NULL so deleting a conversation (FR-18) keeps the dedup-staging row — a
    # re-sync must not silently re-import a thread the user deleted ([[FR-11]]).
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL")
    )
    imported_at: Mapped[datetime] = ts_now()

    __table_args__ = (
        sa.Index("uniq_imported_email_external", "external_id", unique=True),
        sa.Index("ix_imported_email_status", "status"),
    )
