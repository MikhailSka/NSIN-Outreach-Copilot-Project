# ADR-004: Feature-Based Code Organization (Both Sides)

**Status:** Accepted

## Decision

Both backend and frontend are organized **feature-first**, where **one feature ≈ one FR domain**:
`intake · extraction · research · drafting · tracking · analytics`. The frontend follows the vault's
**`nextjs-frontend-developer`** standard (`src/features/<f>/{api,components/{atoms,molecules,organisms},hooks,store,types}`,
thin `app/` routes, cross-cutting code in `src/shared/`). The backend mirrors it with one module per
domain. **Features never import other features**; shared code is extracted to a shared module.

## Context

The codebase is built primarily through AI assistance; from the owner's experience, AI navigates and
edits a **feature-based** layout far more reliably than a layer-based one. The vault's `CLAUDE.md`
mandates the feature-based frontend standard, and that skill requires **co-located tests**, which
directly supports the TDD decision ([[ADR-009-DX-test-driven-development]]). Each feature maps to an FR
group, keeping requirements and code aligned.

## Consequences

**Positive**
- Every artefact has one obvious home; edits stay inside a feature.
- Code maps 1:1 to FRs, and tests co-locate with the feature they verify.
- Matches the mandatory frontend standard, so front and back feel consistent.

**Negative**
- Cross-feature needs must route through the shared module (a little extra ceremony, by design).

**Neutral**
- More folders than a flat layout — the intended trade-off for navigability.

## Alternatives Considered

**Layer-based** (controllers / services / repositories / models) — Pros: conventional. Cons: a single
feature is smeared across many folders; worse for AI navigation and for keeping edits contained.
Why rejected: the exact problem feature-based solves, and the owner has seen AI handle it poorly.

## Related Documentation
- [[ADR-003-ARCH-modular-monolith-hexagonal]] — the modules these features fill
- [[ADR-009-DX-test-driven-development]] — tests co-located per feature
- [[01-requirements/functional/README|Functional requirements]] — the FR domains features map to

<!--
@meta
id: ADR-004-ARCH
domain: architecture
scope: global
tags: [feature-based, atomic-design, code-organization, nextjs]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
