# ADR-001: Pluggable LLM Provider + Free Web Research (AI Tooling)

**Status:** Accepted

## Decision

We will route every LLM call through a single **provider port** with interchangeable adapters
(`claude_code`, `ollama`, `gemini`), selected by configuration. The **default** provider is one the user
**already pays for** (no new spend); a **local** model (Ollama) is available for full on-device privacy.
Company/role research uses **free web sources** only — no paid AI or data APIs.

| Dimension | Chosen (pluggable port) | Hard-wired single cloud API | Local-only |
|-----------|-------------------------|------------------------------|-----------|
| Cost | Reuse existing sub (€0 new) | New per-call billing | €0 |
| Privacy | Local option available | Always off-device | Fully local |
| Performance | Capable provider by default | Capable | Often slow / weaker |
| Swappable / testable | Yes (fake adapter) | No | No |

## Context

Extraction, research synthesis, and drafting ([[FR-05-structured-extraction]],
[[FR-06-company-position-research-brief]], [[FR-07-tailored-reply-draft]]) all need an LLM.
[[FR-14-pluggable-llm-provider]] requires provider-independence; [[NFR-01-cost]] forbids new cost;
[[NFR-02-privacy-confidentiality]] requires a local option; [[NFR-03-performance]] needs a *capable*
provider, which a local-only default would not reliably give. The course rubric grades **AI-tool
selection + justification** (10 pts), which this records.

## Consequences

**Positive**
- Cost and privacy become a configuration choice, not a rewrite.
- A fake adapter makes the whole pipeline testable without a live model (supports [[ADR-009-DX-test-driven-development]]).
- Free research keeps marginal cost near zero.

**Negative**
- We maintain an abstraction plus several adapters.
- Output quality/latency varies by the chosen model.

**Neutral**
- The "default" provider is the user's existing subscription, not a local model — a deliberate cost/performance trade-off.

## Alternatives Considered

**Hard-wire one cloud API** — Pros: simplest code. Cons: cost + privacy lock-in. Why rejected: violates NFR-01/02.
**Local-only model** — Pros: free, fully private. Cons: slower, weaker on research. Why rejected: breaks NFR-03.
**Heavy LLM framework (e.g. LangChain)** — Pros: built-ins. Cons: large dependency for a thin need. Why rejected: unnecessary complexity for a clean port + a few adapters.

## Related Documentation
- [[FR-14-pluggable-llm-provider]] — the requirement this satisfies
- [[NFR-01-cost]] · [[NFR-02-privacy-confidentiality]] · [[NFR-03-performance]] — the forces
- [[ADR-003-ARCH-modular-monolith-hexagonal]] — the port lives behind a hexagonal boundary

<!--
@meta
id: ADR-001-INT
domain: integration
scope: global
tags: [llm, provider, pluggable, ai-tooling, cost, privacy]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
