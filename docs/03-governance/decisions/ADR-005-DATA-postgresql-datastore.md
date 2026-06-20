# ADR-005: PostgreSQL System of Record (Backend-Owned)

**Status:** Accepted

## Decision

We will use a **single PostgreSQL** database as the system of record. The **backend is the only writer**;
the **frontend reads through the API**, never the database directly.

## Context

The tracker ([[FR-09-conversation-tracker]]) must durably store full verbatim conversation threads, the
analysis artifacts (extraction, brief, draft), and timestamped stage history. The analytics
([[FR-13-analytics-metrics]]) need relational queries — funnels, conversions, joins across
conversations and stage events. The owner explicitly wanted a "normal" database to keep analysis
results for future reference. This supersedes the earlier SQLite assumption from the project's first draft.

## Consequences

**Positive**
- Relational queries make the analytics straightforward and fast.
- Durable, single source of truth; mature migration tooling (run via [[ADR-008-INFRA-docker-compose-packaging]]).
- A single-writer rule keeps data invariants in one place.

**Negative**
- Requires running a Postgres instance — mitigated by Docker Compose ([[ADR-008-INFRA-docker-compose-packaging]]).

**Neutral**
- All data access is funnelled through the backend API; the frontend has no direct DB coupling.

## Alternatives Considered

**SQLite** — Pros: zero-setup, file-based. Cons: weaker concurrency and analytical querying; the owner
wanted a real database. Why rejected: insufficient for the analytics + future-product direction.
**A document/NoSQL store** — Pros: schema flexibility. Cons: the core queries (funnel, joins, stage
history) are inherently relational. Why rejected: relational fit is stronger.
**Direct DB access from the frontend** — Pros: fewer hops. Cons: breaks the single-writer rule and the
API contract. Why rejected: couples the UI to the schema.

## Related Documentation
- [[FR-09-conversation-tracker]] · [[FR-13-analytics-metrics]] — the data and query needs
- [[ADR-002-ARCH-fastapi-backend-nextjs-frontend]] — backend owns data access
- [[ADR-008-INFRA-docker-compose-packaging]] — how Postgres + migrations are run

<!--
@meta
id: ADR-005-DATA
domain: data
scope: global
tags: [postgresql, datastore, single-writer, relational]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
