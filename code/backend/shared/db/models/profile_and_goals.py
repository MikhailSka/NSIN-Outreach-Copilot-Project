"""FR-01 — owner profile and goals. Both are effectively singletons in v1."""

import uuid
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shared.db.base import Base
from shared.db.enums import ProfileDocType, ProfileFormat
from shared.db.models._types import created_at, pg_enum, ts_now, updated_at, uuid_pk


class Profile(Base):
    """Uploaded grounding document (FR-01 / RW-3).

    One row = one document (CV, cover letter, or other). Multiple rows may be
    ``is_active=True`` at once; every active document feeds the AI grounding.
    """

    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = uuid_pk()
    filename: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    format: Mapped[ProfileFormat] = mapped_column(
        pg_enum(ProfileFormat, "profile_format"), nullable=False
    )
    doc_type: Mapped[ProfileDocType] = mapped_column(
        pg_enum(ProfileDocType, "profile_doc_type"),
        nullable=False,
        server_default=ProfileDocType.cv.value,
    )
    raw_text: Mapped[str] = mapped_column(sa.Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.true()
    )
    parsed_at: Mapped[datetime] = ts_now()
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    __table_args__ = (sa.Index("ix_profiles_is_active", "is_active"),)


class Goal(Base):
    """Owner goals (FR-01). Effectively a singleton in single-user v1."""

    __tablename__ = "goals"

    id: Mapped[uuid.UUID] = uuid_pk()
    target_roles: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    avoid_roles: Mapped[list[Any] | None] = mapped_column(JSONB)
    priorities: Mapped[list[Any] | None] = mapped_column(JSONB)
    deal_breakers: Mapped[Any | None] = mapped_column(JSONB)
    allow_strategic_exceptions: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.true()
    )
    notes: Mapped[str | None] = mapped_column(sa.Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
