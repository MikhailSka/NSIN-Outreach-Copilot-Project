# ADR-009: Test-Driven Development, Enforced

**Status:** Accepted

## Decision

Development is **test-driven and enforced**. For every feature: **write a failing test first → watch it
fail → implement to green → refactor.** Nothing is considered "done" until its tests pass. Backend tests
use **pytest**; frontend uses **Vitest** (unit/component) and **Playwright** (end-to-end); tests are
**co-located** with the feature they verify.

## Context

This application is built primarily through **AI assistance** (the owner codes with Claude). A known
failure mode is that an AI implements code without actually verifying it works — "seeing it differently"
than reality. The owner therefore requires TDD as a hard rule: validate the idea with a test before/while
building it. This reinforces correctness ([[NFR-06-correctness-no-hallucination]]); the mandatory
frontend standard already requires co-located tests; and FR acceptance criteria translate directly into
tests.

## Consequences

**Positive**
- Behavior is verified, not assumed; regressions are caught; AI mistakes are contained at the test boundary.
- Writing the test first forces a clear, testable specification of each feature.

**Negative**
- Up-front time spent writing tests before implementation.

**Neutral**
- Every feature folder carries its own tests (consistent with [[ADR-004-ARCH-feature-based-organization]]).

## Alternatives Considered

**Test-after / manual testing** — Pros: feels faster initially. Cons: this is exactly the failure mode
to avoid — code that was never independently verified. Why rejected: defeats the purpose.
**No automated tests** — rejected outright; incompatible with NFR-06 and the AI-assisted workflow.

## Related Documentation
- [[NFR-06-correctness-no-hallucination]] — the correctness driver
- [[ADR-004-ARCH-feature-based-organization]] — co-located, per-feature tests
- [[01-requirements/functional/README|Functional requirements]] — acceptance criteria become tests

<!--
@meta
id: ADR-009-DX
domain: developer-experience
scope: global
tags: [tdd, testing, pytest, vitest, playwright, quality]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
