"""Declarative base with a deterministic constraint-naming convention.

The naming convention makes Alembic autogenerate emit stable, predictable names
for unnamed constraints/indexes (so diffs don't churn). Where the DBML specifies
a custom index name (e.g. ``uniq_contacts_email``), the model passes that name
explicitly and the convention does not apply.
"""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Standard SQLAlchemy naming convention (Alembic-recommended). ``%(constraint_name)s``
# lets explicitly-named constraints pass through verbatim.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Single declarative base for every persistence model."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
