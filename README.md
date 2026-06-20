# Outreach Copilot

A **local-first AI copilot** for managing **inbound recruiter outreach**: it captures recruiter
messages (email + LinkedIn), auto-researches the company and role, drafts a tailored reply grounded
in your CV, and tracks every conversation with analytics — on your own machine, at no added cost.
Capture is **non-blocking** (the AI pipeline runs in the background and the dashboard shows live
"Analyzing…" status), and the **LLM provider, model, and a local Ollama engine** — including
in-app model download and a GPU/CPU choice — are all configurable at runtime from Settings.

> **Status:** v1 — **implemented**. All 15 functional requirements are built, the
> stack is dockerized, and the test suite is green (backend pytest, web Vitest,
> Playwright E2E journeys). Documentation is complete.
> Course project for PJATK *Narzędzia Sztucznej Inteligencji* (AI Tools) + portfolio piece.

## Repository structure

| Path | Contents |
|------|----------|
| **[`docs/`](docs/README.md)** | All project documentation — vision, requirements, architecture, decisions, risks. Start at **[docs/README.md](docs/README.md)**. |
| **[`code/`](code/README.md)** | The runnable stack. See **[code/README.md](code/README.md)** for run / configure / test / extend / hand-over. |
| `code/backend/` | FastAPI (Python) — AI pipeline, API, PostgreSQL access. Modular monolith, hexagonal, feature-based. |
| `code/web/` | Next.js — setup, pipeline and analytics dashboard. Feature-based + atomic design. |
| `code/docker-compose.yml` | One-command local stack: web · api · Postgres. |

## What & why

Being head-hunted or job-hunting means a high-volume, multi-channel stream of recruiter outreach.
Handling one message properly (research + a tailored reply) takes ~90 min and doesn't scale, so good
opportunities get triaged away or answered with low effort. No existing tool handles the **inbound
recruiter conversation** locally and privately — that's the gap this fills.
→ [Vision](docs/00-vision/architecture-vision.md) · [Business case](docs/00-vision/business-case.md) · [Market research](docs/00-vision/market-research.md)

## Documentation map

- **Vision & business** — [vision](docs/00-vision/architecture-vision.md) · [business case](docs/00-vision/business-case.md) · [market research](docs/00-vision/market-research.md) · [canvas](docs/00-vision/project-canvas.md) · [roadmap](docs/00-vision/roadmap.md)
- **Requirements** — [functional (15)](docs/01-requirements/functional/README.md) · [non-functional (8)](docs/01-requirements/non-functional/README.md)
- **Architecture** — [application / C4](docs/02-architecture/application-architecture.md) · [data / DBML](docs/02-architecture/data-architecture.md) · [technology](docs/02-architecture/technology-architecture.md)
- **Governance** — [decisions / 11 ADRs](docs/03-governance/decisions/README.md) · [risk register](docs/03-governance/risk-register.md)
- **Course** — [task brief](docs/task-brief.md)

## Tech stack

Python · **FastAPI** · **Next.js** · **PostgreSQL** · pluggable LLM (Claude / Gemini / local Ollama) · **Docker Compose**.
Rationale in the [ADRs](docs/03-governance/decisions/README.md).

## Getting started

The whole stack runs locally with one command ([ADR-008](docs/03-governance/decisions/ADR-008-INFRA-docker-compose-packaging.md)):

```bash
cd code
docker compose up                                  # web · api · db
docker compose run --rm api alembic upgrade head   # create the schema (first run)
# open http://localhost:3000
```

It boots with no `.env` (LLM provider defaults to `fake`, no key, no cost). No cloud
hosting; for real drafts the LLM runs on an existing subscription or a local model at
no added cost. Full run / configure / test instructions: **[code/README.md](code/README.md)**.

## Maintenance & hand-over

The maintenance & hand-over documentation lives in **[code/README.md](code/README.md)** —
prerequisites, quickstart, configuration (env vars + provider options), running the
tests (pytest / Vitest / Playwright), the project structure, how to extend it (add an
LLM provider, change a prompt, replace the CV, add a feature), optional Gmail setup,
and the hand-over notes (owner, known limitations, troubleshooting).

---
*v1 is single-user, local, and not intended for public hosting without authentication
([ADR-010](docs/03-governance/decisions/ADR-010-SEC-no-auth-v1.md)).*
