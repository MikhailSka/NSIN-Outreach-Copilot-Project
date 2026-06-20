# Architecture Decision Records — Outreach Copilot

Nygard format (Decision-first). Each file records one significant, **Accepted** decision for v1.
Decisions trace to the requirements ([[01-requirements/functional/README|FRs]] / [[01-requirements/non-functional/README|NFRs]])
and to [[architecture-vision]] / [[business-case]].

## Index

| ADR | Decision | Domain | Status |
|-----|----------|--------|--------|
| [[ADR-001-INT-llm-provider-and-tooling\|ADR-001]] | Pluggable LLM provider + free web research (the AI tooling) | INT | Accepted |
| [[ADR-002-ARCH-fastapi-backend-nextjs-frontend\|ADR-002]] | FastAPI backend + Next.js frontend over REST/JSON | ARCH | Accepted |
| [[ADR-003-ARCH-modular-monolith-hexagonal\|ADR-003]] | Modular monolith · DDD · hexagonal (ports & adapters) | ARCH | Accepted |
| [[ADR-004-ARCH-feature-based-organization\|ADR-004]] | Feature-based code organization (both sides) | ARCH | Accepted |
| [[ADR-005-DATA-postgresql-datastore\|ADR-005]] | PostgreSQL system of record (backend-owned) | DATA | Accepted |
| [[ADR-006-ARCH-synchronous-pipeline\|ADR-006]] | Asynchronous background pipeline + persisted analysis status + scheduled poller, no broker | ARCH | Accepted (amended) |
| [[ADR-007-INT-gmail-api-intake\|ADR-007]] | Gmail API (OAuth, read-only) for email capture; paste-first | INT | Accepted |
| [[ADR-008-INFRA-docker-compose-packaging\|ADR-008]] | Docker + Docker Compose packaging (mandatory) | INFRA | Accepted |
| [[ADR-009-DX-test-driven-development\|ADR-009]] | Test-Driven Development, enforced | DX | Accepted |
| [[ADR-010-SEC-no-auth-v1\|ADR-010]] | No application auth in v1 (localhost, single-user) | SEC | Accepted |
| [[ADR-011-INFRA-in-app-ollama-management\|ADR-011]] | In-app Ollama engine & model management (start, curated catalog, streaming pull, GPU/CPU device) | INFRA | Accepted |

> **Numbering note.** ADRs **012–016** are referenced from the codebase (Claude provider removed, UI-driven Gmail connect, Gmail incremental sync, per-action LLM config, the action-event analytics log) but their dedicated records are not yet written; they are tracked for a later documentation pass. ADR-011 below is written here because the in-app model-management decision it records is exercised by the changes documented in this set.
