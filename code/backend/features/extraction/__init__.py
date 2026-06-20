"""Extraction feature (FR-05): AI-driven structured extraction of recruiter messages.

Follows the canonical hexagonal template (ADR-003): ``domain`` (pure frozen
dataclass), ``application`` (the Pydantic LLM-output schema, prompt builder, ports,
and use-cases), and ``adapters`` (Postgres outbound repository + HTTP inbound
router). The LLM is an external system, so its raw JSON output is validated with a
Pydantic ``ExtractionPayload`` inside the application layer (the NFR-06
no-hallucination boundary); the domain ``Extraction`` stays a plain dataclass.
"""
