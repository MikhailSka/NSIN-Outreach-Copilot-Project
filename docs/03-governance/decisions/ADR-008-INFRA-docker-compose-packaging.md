# ADR-008: Docker + Docker Compose Packaging (Mandatory)

**Status:** Accepted

## Decision

The whole stack — FastAPI backend, Next.js frontend, and PostgreSQL — is packaged and run with **Docker
and Docker Compose**. `docker compose up` brings the system up; a **single command applies schema
migrations**. This is **mandatory**, not optional.

## Context

The setup must be near-frictionless ([[NFR-05-usability]]: ≤ ~10-min first run) and run on the owner's
**Windows** laptop ([[NFR-08-portability]]), including for the live course demo. The owner explicitly
requires one-command setup and easy schema updates, and explicitly does **not** want to juggle multiple
native installs. No cloud hosting is used ([[NFR-01-cost]]); containers run locally.

## Consequences

**Positive**
- Reproducible, one-command bring-up; clean, low-risk demo on the laptop.
- Postgres, backend, and frontend are isolated and versioned together; migrations run via one command.

**Negative**
- Requires Docker Desktop installed on the machine (a one-time, acceptable prerequisite).

**Neutral**
- An image-build step is part of the workflow.

## Alternatives Considered

**Native install** (Python venv + Node + a locally installed Postgres) — Pros: no Docker dependency.
Cons: multi-step, error-prone on Windows, harder to reproduce for a demo. Why rejected: the owner
explicitly rejected fighting multiple setups.
**Postgres-in-Docker, app native** — Pros: lighter. Cons: still two setup paths. Why rejected:
one-command, everything-containerized is the requirement.

## Related Documentation
- [[NFR-05-usability]] · [[NFR-08-portability]] — setup-time and Windows targets
- [[ADR-005-DATA-postgresql-datastore]] — Postgres + migrations packaged here
- [[ADR-002-ARCH-fastapi-backend-nextjs-frontend]] — the two services composed together

<!--
@meta
id: ADR-008-INFRA
domain: infrastructure
scope: global
tags: [docker, docker-compose, packaging, migrations, deployment]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
