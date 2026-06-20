"""Drafting feature (FR-07): AI-generated tailored reply drafts for a conversation.

Follows the canonical hexagonal template (ADR-003): ``domain`` (pure frozen
dataclasses — ``Draft`` and the ``DraftContext`` input DTO), ``application`` (the
Pydantic LLM-output schema, prompt builder, ports, and the ``GenerateDraft``
use-case), and ``adapters`` (Postgres outbound repository + HTTP inbound router).

The LLM is an external system, so its raw JSON output is validated with a Pydantic
``DraftPayload`` inside the application layer (the never-fabricate boundary); the
domain ``Draft`` stays a plain dataclass. A conversation keeps a 1:N draft history
with exactly one ``is_current=True`` at a time, so regeneration preserves prior
versions. This feature imports no other feature.
"""
