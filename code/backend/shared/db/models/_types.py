"""Reusable column constructs and the PG-enum builder shared by all models.

Keeping these here avoids repeating UUID-PK / timestamp / enum boilerplate in
every table module and guarantees consistency (defaults, server-side functions,
enum value mapping) across the schema.
"""

import enum
import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import func, text
from sqlalchemy.dialects.postgresql import TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column


def pg_enum(py_enum: type[enum.Enum], name: str) -> sa.Enum:
    """Build a native PostgreSQL ENUM type from a Python enum.

    ``values_callable`` makes SQLAlchemy persist each member's ``.value`` (the
    exact DBML label) rather than its ``.name`` — these differ for
    ``MessageSource.import_`` ("import").
    """
    return sa.Enum(
        py_enum,
        name=name,
        values_callable=lambda e: [member.value for member in e],
        # The CREATE TYPE is emitted once with the table that first uses it; the
        # migration creates the types explicitly, so don't auto-create per table.
        create_type=True,
    )


def uuid_pk() -> Mapped[uuid.UUID]:
    """UUID primary key defaulted server-side by pgcrypto's gen_random_uuid()."""
    return mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )


def created_at() -> Mapped[datetime]:
    return mapped_column(TIMESTAMP(timezone=True), nullable=False, server_default=func.now())


def updated_at() -> Mapped[datetime]:
    # onupdate keeps updated_at fresh on ORM updates; server_default seeds inserts.
    return mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


def ts_now(nullable: bool = False) -> Mapped[datetime]:
    """A timestamptz column defaulting to now() (e.g. parsed_at, generated_at)."""
    return mapped_column(
        TIMESTAMP(timezone=True), nullable=nullable, server_default=func.now()
    )
