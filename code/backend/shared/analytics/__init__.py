"""Shared analytics seam — the action-event recorder port + its adapters.

Lives in ``shared`` (like ``shared.llm`` / ``shared.mail``) because MANY features write
to it — extraction, research, drafting, ai_edit, intake, tracking — so the recorder
Protocol must be importable without any cross-feature dependency. The analytics READ
side (the ``AnalyticsQuery`` port + ``ComputeAnalytics``) stays in ``features.analytics``;
this package is the WRITE seam those features emit through (FR-13 / ADR-016).
"""
