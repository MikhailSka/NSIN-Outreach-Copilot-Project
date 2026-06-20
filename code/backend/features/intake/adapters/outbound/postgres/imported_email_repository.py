"""Postgres adapter for the staged-import ``ImportedEmailStore`` (FR-02 / ADR-014).

Maps the ``imported_email`` ORM row ↔ the intake ``ImportedEmail`` application type
and is the sole SQLAlchemy-aware layer for the import staging table. ``store_pending``
is idempotent (skips ``external_id``s already staged, in-batch and in-table);
``next_pending`` / ``next_relevant`` hand each stage its next slice; ``mark`` advances
a row; ``counts`` powers the progress bar; ``newest_cursor`` yields the resume cursor.
``flush`` (not ``commit``) leaves the transaction with the caller.
"""

import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from features.intake.application.ports.outbound import (
    ImportCounts,
    ImportedEmail,
    ImportedMessage,
)
from shared.db.enums import ImportStatus
from shared.db.models.imported_email import ImportedEmail as ImportedEmailRow
from shared.mail.port import RawThread


def _parse_thread_messages(thread_json: str | None) -> tuple[ImportedMessage, ...]:
    """Deserialize ``thread_json`` back into decomposed domain messages."""
    if not thread_json:
        return ()
    try:
        data = json.loads(thread_json)
    except (ValueError, TypeError):
        return ()
    messages: list[ImportedMessage] = []
    for item in data if isinstance(data, list) else []:
        try:
            messages.append(
                ImportedMessage(
                    external_id=str(item["external_id"]),
                    direction=str(item.get("direction", "inbound")),
                    from_address=str(item.get("from_address", "")),
                    body=str(item.get("body", "")),
                    sent_at=datetime.fromisoformat(item["sent_at"]),
                )
            )
        except (KeyError, ValueError, TypeError):
            continue
    return tuple(messages)


def _thread_messages_json(thread: RawThread) -> str:
    """Serialize a thread's decomposed messages to JSON for ``thread_json``."""
    return json.dumps(
        [
            {
                "external_id": message.external_id,
                "direction": message.direction,
                "from_address": message.from_address,
                "body": message.body,
                "sent_at": message.sent_at.isoformat(),
            }
            for message in thread.messages
        ]
    )


class PostgresImportedEmailRepository:
    """Implements ``features.intake.application.ports.outbound.ImportedEmailStore``."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(row: ImportedEmailRow) -> ImportedEmail:
        return ImportedEmail(
            id=row.id,
            external_id=row.external_id,
            from_address=row.from_address,
            subject=row.subject,
            body=row.body,
            received_at=row.received_at,
            status=row.status.value,
            messages=_parse_thread_messages(row.thread_json),
        )

    async def store_pending(self, threads: list[RawThread]) -> int:
        if not threads:
            return 0
        ids = [t.thread_id for t in threads]
        existing = set(
            (
                await self._session.execute(
                    select(ImportedEmailRow.external_id).where(
                        ImportedEmailRow.external_id.in_(ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        seen: set[str] = set()
        stored = 0
        for thread in threads:
            if thread.thread_id in existing or thread.thread_id in seen:
                continue
            seen.add(thread.thread_id)
            self._session.add(
                ImportedEmailRow(
                    external_id=thread.thread_id,
                    from_address=thread.from_address,
                    subject=thread.subject,
                    body=thread.preview,
                    thread_json=_thread_messages_json(thread),
                    received_at=thread.received_at,
                )
            )
            stored += 1
        await self._session.flush()
        return stored

    async def _next(self, status: ImportStatus, limit: int) -> list[ImportedEmail]:
        # Atomically *claim* the next rows: ``FOR UPDATE SKIP LOCKED`` is the Postgres
        # work-queue pattern — it row-locks each returned row until this request's
        # transaction commits (after ``mark``), and SKIPs rows another in-flight worker
        # already locked. Without it, two overlapping stage requests (e.g. a retry, a
        # second tab, or a driver racing the dashboard loop) grab the *same* top row and
        # both consolidate it — duplicating its messages and racing to INSERT the same
        # contact (the ``uniq_contacts_email`` violation). The claim makes every stage
        # genuinely partial-safe / resumable as ADR-014 promises.
        rows = (
            (
                await self._session.execute(
                    select(ImportedEmailRow)
                    .where(ImportedEmailRow.status == status)
                    .order_by(ImportedEmailRow.received_at.desc())
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_domain(row) for row in rows]

    async def next_pending(self, limit: int) -> list[ImportedEmail]:
        return await self._next(ImportStatus.pending, limit)

    async def next_relevant(self, limit: int) -> list[ImportedEmail]:
        return await self._next(ImportStatus.relevant, limit)

    async def mark(
        self, email_id: UUID, status: str, conversation_id: UUID | None = None
    ) -> None:
        values: dict[str, object] = {"status": ImportStatus(status)}
        if conversation_id is not None:
            values["conversation_id"] = conversation_id
        await self._session.execute(
            update(ImportedEmailRow)
            .where(ImportedEmailRow.id == email_id)
            .values(**values)
        )
        await self._session.flush()

    async def counts(self) -> ImportCounts:
        rows = (
            await self._session.execute(
                select(ImportedEmailRow.status, func.count())
                .group_by(ImportedEmailRow.status)
            )
        ).all()
        by_status = {status.value: count for status, count in rows}
        return ImportCounts(
            total=sum(by_status.values()),
            pending=by_status.get(ImportStatus.pending.value, 0),
            relevant=by_status.get(ImportStatus.relevant.value, 0),
            not_relevant=by_status.get(ImportStatus.not_relevant.value, 0),
            analyzed=by_status.get(ImportStatus.analyzed.value, 0),
        )

    async def newest_cursor(self) -> str | None:
        newest = (
            await self._session.execute(
                select(func.max(ImportedEmailRow.received_at))
            )
        ).scalar_one_or_none()
        if newest is None:
            return None
        return str(int(newest.timestamp()))

    async def delete_all(self) -> int:
        """Delete every staged import row (FR-18 reset-history) — a clean slate so the
        dashboard returns to the import-history prompt. Single bulk DELETE; returns the
        number removed."""
        result = await self._session.execute(delete(ImportedEmailRow))
        await self._session.flush()
        return result.rowcount or 0
