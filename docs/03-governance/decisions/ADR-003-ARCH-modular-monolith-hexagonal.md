# ADR-003: Modular Monolith · DDD · Hexagonal (Ports & Adapters)

**Status:** Accepted

## Decision

The backend is a **single deployable modular monolith**, organized into **domain modules** (DDD), with a
**hexagonal (ports & adapters)** boundary isolating every external dependency — the LLM, mail, web
research, and the database — behind a port.

## Context

v1 is single-user and local, so microservices would add operations for no benefit. But the app must
**extend cleanly** and is **AI-edited**, so it needs clear internal seams to keep changes contained
([[NFR-07-maintainability]]). The cost/privacy decisions ([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]])
depend on swapping providers freely, which only works if external systems sit behind ports
([[ADR-001-INT-llm-provider-and-tooling]]). Richards' modularity guidance favors high cohesion within a
module and low coupling across, which a well-structured monolith provides.

## Consequences

**Positive**
- One process to run, build, and demo — minimal operational surface.
- External dependencies are swappable and **mockable**, enabling fast tests ([[ADR-009-DX-test-driven-development]]).
- Clear domain boundaries keep AI-driven edits from bleeding across modules.

**Negative**
- Boundaries are a discipline, not enforced by separate deployables — they can erode without review.

**Neutral**
- It is intentionally a monolith, not microservices; horizontal split is a v2+ concern if ever needed.

## Alternatives Considered

**Microservices** — Pros: independent scaling. Cons: heavy ops, network seams. Why rejected: absurd for a single-user local tool.
**Layered-by-type** (all controllers / all services / all models) — Pros: familiar. Cons: scatters a feature across the tree; poor cohesion. Why rejected: superseded by feature-based ([[ADR-004-ARCH-feature-based-organization]]).
**Direct calls to external SDKs (no ports)** — Pros: less code. Cons: no swap, no mocking. Why rejected: breaks cost/privacy/testability.

## Related Documentation
- [[ADR-001-INT-llm-provider-and-tooling]] — a port behind this boundary
- [[ADR-004-ARCH-feature-based-organization]] — how the modules are laid out
- [[NFR-07-maintainability]] — the maintainability driver

<!--
@meta
id: ADR-003-ARCH
domain: architecture
scope: global
tags: [modular-monolith, ddd, hexagonal, ports-adapters]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
