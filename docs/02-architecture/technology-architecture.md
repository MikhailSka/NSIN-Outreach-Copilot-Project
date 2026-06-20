# Technology Architecture — Outreach Copilot

**TOGAF Phase D · Status: Draft · 2026-05-31**

The concrete stack realizing the application architecture. Every choice traces to an ADR; this document
records *what* and *which version*, not *why* (the why is in [[03-governance/decisions/README|the ADRs]]).

## Stack

| Layer | Technology | Notes / ADR |
|-------|-----------|-------------|
| **Frontend** | Next.js (App Router, RSC) · TypeScript · Tailwind · shadcn/ui · Recharts (analytics) | [[ADR-002-ARCH-fastapi-backend-nextjs-frontend]] · structure per `nextjs-frontend-developer` |
| **Backend** | Python 3.12 · FastAPI · Uvicorn (ASGI) · Pydantic v2 | [[ADR-002-ARCH-fastapi-backend-nextjs-frontend]]; Pydantic = the extraction validation ([[NFR-06-correctness-no-hallucination]]) |
| **Persistence** | PostgreSQL 16 · SQLAlchemy 2.0 (async) · Alembic (migrations) | [[ADR-005-DATA-postgresql-datastore]] · [[data-architecture]] |
| **LLM (pluggable)** | Provider port + adapters: Claude (Claude Code SDK / subscription) · Google Gemini (AI Studio) · local Ollama | [[ADR-001-INT-llm-provider-and-tooling]] · default = existing subscription ([[NFR-01-cost]]) |
| **Email intake** | Gmail API · `google-api-python-client` + `google-auth-oauthlib` (OAuth, read-only) | [[ADR-007-INT-gmail-api-intake]] |
| **Web research** | `httpx` (async) · HTML parser (selectolax/BeautifulSoup) · free search/fetch | [[FR-06-company-position-research-brief]]; free sources only ([[NFR-01-cost]]) |
| **Async I/O** | `httpx` async clients for all LLM + web calls | [[NFR-03-performance]] |
| **Testing** | pytest (+ pytest-asyncio, respx) · Vitest + React Testing Library · Playwright (E2E) | [[ADR-009-DX-test-driven-development]] |
| **Quality** | ruff + mypy (Python) · ESLint + Prettier (TS) | — |
| **Packaging** | Docker · Docker Compose (services: `web`, `api`, `db`) | [[ADR-008-INFRA-docker-compose-packaging]] |

## Deployment view (local)

Everything runs on the owner's machine via Docker Compose — no cloud hosting ([[NFR-01-cost]], [[NFR-08-portability]]).

```mermaid
flowchart LR
    subgraph machine["Owner's machine — Docker Compose"]
        web["web — Next.js :3000"]
        api["api — FastAPI/Uvicorn :8000"]
        db[("db — PostgreSQL 16 :5432\nvolume: pgdata")]
    end
    gmail["Gmail API"]
    websrc["Free web sources"]
    llm["LLM provider\n(subscription / Gemini / local Ollama)"]

    web -->|REST/JSON| api
    api -->|SQL| db
    api -->|OAuth, read-only| gmail
    api -->|HTTPS| websrc
    api -->|API / local| llm
```

- **One command up:** `docker compose up`. **Migrations:** `docker compose run --rm api alembic upgrade head`.
- **Volumes:** `pgdata` persists the database between runs.
- If the LLM provider is **local Ollama**, it runs as an additional service / on the host; otherwise the
  `api` calls the chosen cloud provider.

## Configuration & secrets

- All configuration via **environment variables** (a `.env` file, git-ignored); nothing secret in source ([[NFR-02-privacy-confidentiality]]).
- Key settings: `LLM_PROVIDER` + `LLM_MODEL`, provider key **reference**, Gmail OAuth client + token path, `DATABASE_URL`.
- An `.env.example` documents every variable (supports the ≤10-min setup, [[NFR-05-usability]]).

## NFR traceability (how the stack meets the targets)

| NFR | Met by |
|-----|--------|
| [[NFR-01-cost]] | Local Docker (no hosting); LLM via existing subscription; free web sources |
| [[NFR-02-privacy-confidentiality]] | Local Postgres + files; env-var secrets; provider choice incl. local Ollama |
| [[NFR-03-performance]] | FastAPI + async `httpx` overlap the slow LLM/web waits |
| [[NFR-06-correctness-no-hallucination]] | Pydantic v2 schema validation on extraction |
| [[NFR-07-maintainability]] | LLM provider port + adapters; Alembic migrations |
| [[NFR-08-portability]] | Docker Compose runs on Windows; default needs only local components |

## Related Documentation
- [[03-governance/decisions/README|ADRs]] — the rationale for each choice
- [[application-architecture]] — the C4 views this stack implements
- [[data-architecture]] — the schema Alembic migrates
