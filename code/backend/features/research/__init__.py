"""Research feature (FR-06): automatic company + position research brief.

Follows the canonical hexagonal template (ADR-003): ``domain`` (pure frozen
dataclasses), ``application`` (the Pydantic LLM-output schema, prompt builder,
ports, and the ``BuildBrief`` use-case), and ``adapters`` (a free ``httpx`` web
adapter + a Postgres outbound repository + an HTTP inbound read router).

Web search/fetch and the LLM are external systems that fail in normal use, so
``BuildBrief`` degrades gracefully (NFR-04): a failed search or unreachable job
link never raises — it sets a ``fit_flag`` and the brief is still produced and
persisted. The LLM's raw JSON is validated with a Pydantic ``BriefPayload``
inside the application layer; the domain ``Brief`` stays a plain dataclass.
"""
