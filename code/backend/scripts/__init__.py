"""Operational scripts (not part of the importable application package).

These are runnable utilities executed with ``python -m scripts.<name>`` inside the
``api`` container (``PYTHONPATH=/app``). They import ``app.settings`` / ``shared.db``
and connect via the configured ``DATABASE_URL`` — the dev database, never the test
database. Nothing in ``app``/``features``/``orchestrator`` imports this package.
"""
