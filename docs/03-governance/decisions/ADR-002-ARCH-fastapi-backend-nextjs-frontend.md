# ADR-002: FastAPI Backend + Next.js Frontend over REST/JSON

**Status:** Accepted

## Decision

We will build a **FastAPI (Python)** backend that owns the AI pipeline and the database and exposes a
**REST/JSON API**, and a separate **Next.js** frontend that consumes it. The backend framework is
**FastAPI**, chosen over Flask and Django.

| Dimension | FastAPI (chosen) | Flask | Django |
|-----------|------------------|-------|--------|
| Async I/O (LLM + web) | Native | Bolt-on | Improving, not native |
| Input validation | Pydantic, built-in | Add a library | DRF serializers |
| API contract for the frontend | Auto OpenAPI | Manual | DRF schema |
| Weight | Light, API-first | Light | Heavy (ORM/admin/auth) |
| Fit for AI backends | De-facto standard | Workable | Overkill for v1 |

## Context

The pipeline ([[FR-05-structured-extraction]]–[[FR-07-tailored-reply-draft]]) is **I/O-bound** — most
time is spent waiting on LLM and web-research calls — so async matters for [[NFR-03-performance]].
Extraction must be **schema-validated** ([[NFR-06-correctness-no-hallucination]]), which is Pydantic's
core job. The frontend is **Next.js** ([[FR-12-pipeline-dashboard]], [[FR-13-analytics-metrics]]). The
owner is more familiar with Flask but explicitly asked for the choice that is better for **future**
development.

## Consequences

**Positive**
- Async fits the LLM/web waiting; Pydantic *is* the extraction validation we already require.
- Auto-generated OpenAPI gives the Next.js client a typed contract for free.
- FastAPI is the common choice for AI backends → more examples and community help.

**Negative**
- The owner is less familiar with FastAPI than Flask — mitigated by coding with AI assistance, and by
  FastAPI's explicit type hints (which AI gets right more reliably).

**Neutral**
- Two processes (backend + frontend) rather than one — a clean separation, packaged together via [[ADR-008-INFRA-docker-compose-packaging]].

## Alternatives Considered

**Flask** — Pros: owner-familiar, minimal. Cons: synchronous; validation/serialization is manual.
Why rejected: the async + validation needs (NFR-03/06) and future growth favor FastAPI.
**Django (+ DRF)** — Pros: batteries (ORM, admin, auth, migrations). Cons: heavy, ORM-centric, weaker
async story; its strengths (multi-user, admin) aren't needed in single-user v1. Why rejected: overkill
now; can be revisited only if productization demands its batteries.
**Next.js full-stack (Python only as an AI micro-service)** — Pros: one framework. Cons: splits the
Python pipeline awkwardly behind a thin service; weaker domain structure on the Python side.
Why rejected: the pipeline is the heart of the app and deserves a first-class Python backend.

## Related Documentation
- [[FR-12-pipeline-dashboard]] · [[FR-13-analytics-metrics]] — the Next.js surface
- [[NFR-03-performance]] · [[NFR-06-correctness-no-hallucination]] — the forces behind FastAPI
- [[ADR-003-ARCH-modular-monolith-hexagonal]] · [[ADR-005-DATA-postgresql-datastore]] — backend internals

<!--
@meta
id: ADR-002-ARCH
domain: architecture
scope: global
tags: [fastapi, nextjs, rest, backend, frontend, python]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
