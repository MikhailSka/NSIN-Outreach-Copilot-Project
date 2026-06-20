"""Persistence layer (ADR-005). Pure SQLAlchemy 2.0 — no feature/business logic.

Exposes the declarative ``Base``, the async engine/session factory, and the
``get_session`` FastAPI dependency. Models live in ``shared.db.models``.
"""
