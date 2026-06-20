"""Tracking feature (FR-09/FR-10/FR-11): contacts, conversations, the verbatim
message thread, and append-only stage history.

This module is the canonical hexagonal template (ADR-003): ``domain`` (pure),
``application/ports`` (Protocol contracts), ``adapters/outbound/postgres``
(SQLAlchemy implementations). Inc 2 establishes the persistence layer; domain
rules and use-cases follow in a later increment.
"""
