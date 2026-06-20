"""Pydantic v2 request/response models for the FR-03 manual paste intake API.

These are the HTTP boundary DTOs — they never leak into the domain or application
layers. The request's ``source`` field reuses the :class:`Channel` enum (it names the
medium the message came from — LinkedIn / email / other) and the router maps it to
the ``channel`` argument of the ``IngestPaste`` use-case. Enum fields serialize to
their string values because the shared enums are :class:`enum.StrEnum`.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from shared.db.enums import Channel

# Upper bound on a history import (ADR-014). The UI offers 50/100/1000; the API caps
# any request so a typo can't trigger an unbounded import.
_MAX_IMPORT = 2000


class PasteRequest(BaseModel):
    """``POST /messages`` body — a recruiter message the user pasted (FR-03).

    ``body`` is required; everything else is optional. ``source`` defaults to
    ``linkedin`` (the dominant intake channel). ``job_url`` is accepted for a stable
    contract but is not persisted this increment (consumed by the FR-06 pipeline).

    ``message_date`` is the message's **real source date** (FR-03): the optional date
    picker that **defaults to today** and is user-overridable. When supplied it becomes
    the captured ``message.sent_at`` ([[FR-09]]), so a back-dated paste orders into its
    true place in the thread + list and buckets under that date in analytics; when
    omitted, ``IngestPaste`` defaults it to now (UTC). A plain ``date`` (no time) is
    accepted and coerced to that day at UTC midnight. ``pasted_at``/``ingested_at`` (the
    insert time) stays audit-only and is never used for ordering.
    """

    body: str
    source: Channel = Channel.linkedin
    sender_name: str | None = None
    sender_email: str | None = None
    job_url: str | None = None
    message_date: datetime | None = None


class PasteResponse(BaseModel):
    """``POST /messages`` response — the id of the conversation that was opened."""

    conversation_id: UUID


class PollResponse(BaseModel):
    """``POST /intake/poll`` response — the outcome of one incremental sync (FR-02).

    Mirrors the application ``PollResult``: ``captured`` recruitment messages opened a
    conversation and ran the pipeline, ``discarded`` non-recruitment messages were
    read and thrown away (FR-04 — never stored), ``skipped`` were already ingested
    (idempotent), and ``new_cursor`` is the resume point for the next poll.
    """

    captured: int
    discarded: int
    skipped: int
    new_cursor: str | None = None


# --- FR-02 / ADR-014: staged history import (load → triage → analyze) -------


class ImportLoadRequest(BaseModel):
    """``POST /intake/gmail/import/load`` body — Stage 1, one page.

    ``limit`` is the chosen history depth (50 / 100 / 1000, capped at ``_MAX_IMPORT``);
    ``page_token`` continues from the previous page (omit for the first).
    """

    limit: int = Field(ge=1, le=_MAX_IMPORT)
    page_token: str | None = None


class ImportLoadResponse(BaseModel):
    """Stage-1 progress: how many raw rows are staged vs the target."""

    loaded: int
    target: int
    next_page_token: str | None = None
    done: bool


class ImportStageRequest(BaseModel):
    """``POST .../triage`` or ``.../analyze`` body — optional batch size override."""

    batch_size: int | None = Field(default=None, ge=1, le=100)


class ImportCountsModel(BaseModel):
    """Per-stage row counts — the source of the progress bar (FR-02 / ADR-014)."""

    total: int
    pending: int
    relevant: int
    not_relevant: int
    analyzed: int
    done: bool


class ImportStageResponse(BaseModel):
    """Stage-2/3 progress: how many this batch processed + the live counts."""

    processed: int
    counts: ImportCountsModel
    done: bool


# --- FR-02 / ADR-014: background incremental sync + progress -----------------


class SyncStartResponse(BaseModel):
    """``POST /intake/sync/start`` response — the sync was *scheduled* (FR-02).

    ``started`` is True once the background sync has been kicked off and the progress
    store marked running; the request returns immediately. The UI then polls
    ``GET /intake/sync/progress``. (Unlike the blocking ``POST /intake/poll``, no counts
    are available yet — they accrue on the progress endpoint.)
    """

    started: bool


class SyncProgressResponse(BaseModel):
    """``GET /intake/sync/progress`` response — the live incremental-sync snapshot.

    Mirrors the in-memory ``SyncProgress``: ``running`` while the background sync is in
    flight; ``processed`` of ``found`` messages routed so far (``found == 0`` → the UI
    shows an indeterminate bar); ``captured`` / ``discarded`` / ``skipped`` break down the
    routed messages; ``done`` flips true when the sync finishes, ``ok`` says success vs
    failure, and ``error`` carries the reason on failure (e.g. Gmail auth expired).
    """

    running: bool
    processed: int
    found: int
    captured: int
    discarded: int
    skipped: int
    done: bool
    ok: bool
    error: str | None = None
