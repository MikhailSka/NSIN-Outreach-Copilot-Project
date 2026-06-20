"""AI-edit feature (FR-19): the ``ai_edit`` action over an existing conversation.

The fifth action in the canonical AI-action catalog (ADR-015). It takes a plain
instruction (+ optional pasted context), grounds it on the conversation and the
owner's profile/goals, and returns a STRUCTURED PROPOSED PATCH — never free text,
never auto-applied. The user previews the before/after and confirms; only on
confirm does ``ApplyAiEdit`` persist it through the existing tracker/research write
use-cases.

Two invariants make it trustworthy and gradable (FR-19 / NFR-06):

- **Propose, never auto-apply.** ``ProposeAiEdit`` writes nothing; it just returns a
  patch (or a refusal).
- **Grounded or refused.** An out-of-scope, ungrounded, or off-limits instruction
  yields ``grounded=false`` + a reason and NO patch — it never fabricates. Mirrors
  ``ClassifyRelevance``'s never-raise discipline: a provider error or output that is
  unparseable after one retry degrades to a safe refusal, not a 500.

Follows the canonical hexagonal template (ADR-003): ``domain`` (pure frozen
dataclasses for the patch ops + result), ``application`` (the Pydantic LLM-output
schema, the prompt builder, and the two use-cases), and ``adapters`` (the HTTP
inbound router). Like the other LLM use-cases the raw model JSON is validated with a
Pydantic payload inside the application layer; the domain stays plain.
"""
