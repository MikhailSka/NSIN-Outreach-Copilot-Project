"""Analytics feature (FR-13): before/after metrics computed from stored data only.

Mirrors the canonical hexagonal template (ADR-003): ``domain`` (pure frozen
dataclasses), ``application/ports`` (the read-side ``AnalyticsQuery`` Protocol) and
``application/use_cases`` (``ComputeAnalytics`` — pure orchestration over the port),
``adapters/outbound/postgres`` (the sole SQLAlchemy aggregate layer), and
``adapters/inbound/http`` (the ``GET /analytics`` transport).

Every metric derives ONLY from already-persisted rows (conversations, stage_events)
— no external calls (FR-13 business rule). The before/after handling-time figure
uses the documented baseline constants from config (default 90 → 5 min) so the claim
stays transparent.
"""
