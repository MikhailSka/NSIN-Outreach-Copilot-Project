# Outreach Copilot — code

The implementation of **Outreach Copilot**, a local-first AI copilot for inbound
recruiter outreach: it captures recruiter messages, extracts the opportunity,
researches the company/role, drafts a tailored reply grounded in your CV, and tracks
every conversation with analytics — on your own machine, at no added cost. This
directory is the runnable stack (FastAPI backend, Next.js web, PostgreSQL) packaged
with Docker Compose. For the why, requirements, architecture and decisions, see the
project documentation in [`../docs`](../docs/README.md).

This README is the **maintenance & hand-over** guide (NFR-07): how to run, configure,
test, and extend the system, and what a new maintainer needs to know.

---

## Prerequisites

- **Docker Desktop** (Compose v2). That's the only hard requirement — Python, Node,
  pnpm and PostgreSQL all run inside containers.
- Optional, for running tools on the host instead of in containers: Python 3.12 +
  [uv](https://docs.astral.sh/uv/), Node 20+ with pnpm 9.

Verify Docker is running: `docker --version` and `docker compose version`.

---

## Quickstart

```bash
cd code
docker compose up                         # builds & starts web, api, db
docker compose run --rm api alembic upgrade head   # create the schema (first run)
```

Then open **http://localhost:3000**. The API is on **http://localhost:8000**
(`/health` returns `{"status":"ok"}`; interactive docs at `/docs`).

- **No `.env` needed to start.** Without one the stack boots with `LLM_PROVIDER=fake`,
  so the app runs end-to-end at zero cost — capture, tracking, pipeline and analytics
  all work. The fake provider does not produce real extractions/drafts (the AI
  pipeline degrades gracefully — see [Configuration](#configuration)); add a real
  provider to get tailored drafts.
- **Capture is non-blocking.** `POST /messages` (and re-analyze) persist the conversation +
  verbatim message and return immediately, then run extract → research → draft on an
  in-process background task ([ADR-006](../docs/03-governance/decisions/ADR-006-ARCH-synchronous-pipeline.md)).
  The conversation's `analysis_status` (`analyzing` → `ready`/`failed`) is persisted, so the
  dashboard shows an "Analyzing…" badge and polls `GET /conversations/{id}/analysis-status`
  until it clears — surviving navigation/refresh. If the app restarts mid-run the row stays
  `analyzing` until you re-analyze (single-user/local trade-off); nothing captured is lost.
- **Setup guidance (FR-17).** On first run the dashboard shows amber "finish setting up"
  banners for each incomplete step — **Profile** (CV + a target role → `/setup`),
  **AI model** (pick a real provider; the default `fake` is a no-op stub → `/settings`),
  and **Gmail** (optional connect → `/settings`) — each deep-linking to the page that
  resolves it. They disappear as you complete each step.
- The database is the `db` service (Postgres 16) with a named volume `pgdata`, so data
  survives `docker compose down`. To wipe it, add `-v`: `docker compose down -v`.
- The migration step is only needed on first run and after pulling new migrations.

Services (from `docker-compose.yml`):

| Service | Port | What |
|---------|------|------|
| `web` | 3000 | Next.js dashboard (dev server, hot-reload) |
| `api` | 8000 | FastAPI backend (uvicorn `--reload`) |
| `db`  | 5432 | PostgreSQL 16 (`outreach`/`outreach`/`outreach`) |

Both `web` and `api` bind-mount their source for hot-reload during development.

---

## Configuration

Configuration is via environment variables, conventionally in `code/.env` (git-ignored).
Copy the template and edit:

```bash
cp .env.example .env
```

`docker-compose.yml` loads `.env` into the `api` service (`required: false`, so its
absence is fine). The web service needs no secrets.

| Variable | Default | Purpose |
|----------|---------|---------|
| `LLM_PROVIDER` | `fake` | Which LLM adapter to use: `fake`, `ollama`, `gemini` (FR-14 / [ADR-001](../docs/03-governance/decisions/README.md) / [ADR-012](../docs/03-governance/decisions/README.md)). |
| `LLM_MODEL` | `gemini-1.5-flash` | Model name passed to the provider. |
| `LLM_API_KEY_REF` | `GEMINI_API_KEY` | **Name** of the env var holding the real key (not the key itself). The factory reads `os.environ[LLM_API_KEY_REF]`. |
| `GEMINI_API_KEY` | — | The actual secret, set only in `.env`. Required for `gemini` (free tier). |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Base URL for a local Ollama server (no key needed). Also settable at runtime from Settings (set automatically when you start the bundled engine). |
| `OLLAMA_DEVICE` | — | **Legacy / superseded.** The GPU/CPU device is now a persisted setting (`ollama_device`, default `gpu`) chosen in Settings ([ADR-011](../docs/03-governance/decisions/ADR-011-INFRA-in-app-ollama-management.md)); this env var is **ignored** by the engine adapter, which reads the persisted value. Kept only for backward reference. |
| `DATABASE_URL` | `postgresql+asyncpg://outreach:outreach@db:5432/outreach` | Async Postgres DSN. Set in compose; override only for an external DB. |
| `GMAIL_OAUTH_CLIENT_ID` | — | **Secret, set only in `.env`.** Your Google **OAuth client ID**. Required only to enable Gmail auto-capture (FR-02 / [ADR-013](../docs/03-governance/decisions/README.md)); with it set, Settings shows a pure **Connect Gmail** button. See [Gmail setup](#gmail-setup-optional). |
| `GMAIL_OAUTH_CLIENT_SECRET` | — | **Secret, set only in `.env`.** Your Google **OAuth client secret**. Required only to enable Gmail auto-capture. See [Gmail setup](#gmail-setup-optional). |
| `GMAIL_OAUTH_REDIRECT_URI` | `http://localhost:8000/settings/gmail/callback` | OAuth redirect for the UI **Connect Gmail** flow (FR-02 / [ADR-013](../docs/03-governance/decisions/README.md)). Must match the redirect URI registered on your Google OAuth client. See [Gmail setup](#gmail-setup-optional). |
| `GMAIL_POLL_INTERVAL_SECONDS` | `300` | Advisory poll cadence for auto-capture. |
| `GMAIL_CREDENTIALS_PATH` | — | **Legacy / unused.** Gmail is now connected from the UI (token stored on the settings row), not from a mounted file. Kept only for backward compatibility. |
| `GMAIL_TOKEN_PATH` | — | **Legacy / unused.** Superseded by the UI connect flow ([ADR-013](../docs/03-governance/decisions/README.md)). |
| `MANUAL_MINUTES` | `90` | Baseline minutes to handle one message manually (analytics, FR-13). |
| `ASSISTED_MINUTES` | `5` | Baseline minutes to handle one message with the Copilot. The "time saved" figure is `(MANUAL_MINUTES − ASSISTED_MINUTES) × conversations`. |
| `WEB_ORIGIN` | `http://localhost:3000` | CORS origin the API allows. |

### Choosing a provider (the €0 default and why)

The LLM is **pluggable** ([ADR-001](../docs/03-governance/decisions/README.md),
[ADR-012](../docs/03-governance/decisions/README.md)). The core principle is **no added
cost** (NFR-01): both real providers are **€0** — a local model or a free-tier cloud model.

- **`fake`** (default) — deterministic stub, no key, no network, no cost. The whole app
  runs; the AI pipeline (extract → research → draft) **degrades gracefully** rather
  than failing (NFR-04): a captured conversation and its verbatim message are always
  stored, but no real extraction/draft is produced. Ideal for development, tests, demos
  of capture/tracking/analytics.
- **`ollama`** — a model running locally (e.g. Llama 3, Qwen2.5). Fully local, €0 marginal
  cost, no data leaves the machine. The whole local-model lifecycle is **drivable from the
  Settings UI** ([ADR-011](../docs/03-governance/decisions/ADR-011-INFRA-in-app-ollama-management.md)):
  **Start Ollama** boots the bundled engine container and auto-sets `OLLAMA_BASE_URL`; a single
  **Download a model** control both searches a curated catalog (per-size download buttons) and
  accepts an exact tag (e.g. `qwen2.5:1.5b`); downloads run in the background with a live progress
  bar that **re-attaches after you navigate away**; and a **GPU / CPU** selector chooses the
  compute device (default GPU reserves your NVIDIA card; CPU avoids it). Or just point
  `OLLAMA_BASE_URL` at an Ollama you run yourself.
- **`gemini`** — uses a Gemini key (`GEMINI_API_KEY`), free tier.

> The Anthropic / Claude provider was **removed** ([ADR-012](../docs/03-governance/decisions/README.md)):
> an Anthropic API key is billed per-use, separately from a Claude.ai subscription, so it
> was never actually free — it broke NFR-01.

A misconfigured provider fails fast at startup with a clear `ConfigurationError`
naming the missing piece (e.g. "Missing API key: set the 'GEMINI_API_KEY'
environment variable…"), so problems surface before the first request, not mid-flight.

---

## Running tests

All test commands run inside the containers (no host toolchain needed).

**Backend** — pytest (unit + integration over an in-memory SQLite + fakes; no live
model, no network):

```bash
docker compose run --rm api pytest          # full suite
docker compose run --rm api pytest -q tests/unit   # a subset
docker compose run --rm api ruff check .    # lint
docker compose run --rm api mypy .          # type-check
```

**Web** — Vitest (unit/component) + TypeScript + ESLint:

```bash
docker compose exec -T web pnpm test        # vitest (requires the stack to be up)
docker compose exec -T web pnpm typecheck   # tsc --noEmit
docker compose exec -T web pnpm lint        # next lint
```

> Use `docker compose run --rm web pnpm test` instead if the stack is not already
> running.

**End-to-end** — Playwright, driven against the running app at
`http://localhost:3000` (specs in [`web/e2e/`](web/e2e)). The browser binary is **not**
bundled, so install it once per container:

```bash
docker compose up -d                                       # app must be running
docker compose exec -T web pnpm exec playwright install --with-deps chromium  # one-time
docker compose exec -T web pnpm exec playwright test       # run the journeys
```

The E2E specs cover, on the default `fake` provider: the **setup** journey (upload a
CV, save goals, see the active profile), the **capture** journey (paste a message →
it appears in the pipeline needing a response → its verbatim text shows in the
thread), **analytics** (non-zero minutes saved with the before/after baseline), and
**send-assist** (FR-15). The send-assist spec asserts the captured/needs-response
state always, and drives "Mark as sent" → stage `Replied` / needs-response cleared
**only when a draft exists** (i.e. a real LLM provider is configured); on the `fake`
provider there is no draft, so that step is reported as **skipped** by design.

If the Chromium download is slow or blocked in your environment, the E2E specs are
still committed and valid — just run `pnpm exec playwright install chromium` once when
you can, then `pnpm exec playwright test`.

### Demo data

To populate the **dev** database with clean, realistic, fully-analyzed content — so
every screen (pipeline, conversation detail, analytics, setup) shows real data without
a live LLM — run the seed script:

```bash
docker compose run --rm api python -m scripts.seed_demo
```

It is **idempotent**: each run first wipes the business tables, then reseeds. It
inserts an active CV + cover letter and goals, plus seven recruiter conversations
spread across the pipeline (new / researching / replied / in conversation / interview /
closed-won) at real companies, each fully populated — verbatim messages, a structured
extraction, a research brief, a tailored draft, advisory flags, and a consistent stage
history — with timestamps spread over the last ~3 weeks so the analytics funnel,
status mix, channel mix and time-saved all render meaningfully. The AI artifacts are
written directly (no model call), so the script works on the default `fake` provider.

It targets the configured `DATABASE_URL` (the `outreach` dev DB) and never touches the
`outreach_test` database used by the suite. The script prints a row-count summary when
it finishes. Source: [`backend/scripts/seed_demo.py`](backend/scripts/seed_demo.py).

---

## Project structure

```
code/
├── docker-compose.yml        # one-command stack: web · api · db
├── .env.example              # config template (copy to .env)
├── backend/                  # FastAPI · modular monolith · hexagonal (ports & adapters)
│   ├── app/                  # composition root + FastAPI wiring
│   │   ├── main.py           #   app factory, routers, error→HTTP handlers, /health
│   │   ├── composition.py    #   THE place dependencies are wired (which adapter for which port)
│   │   └── settings.py       #   env-driven Settings (pydantic-settings)
│   ├── shared/               # cross-cutting code shared by features
│   │   ├── llm/              #   LLM port + adapters + factory  ← add a provider here
│   │   │   ├── port.py       #     LLMProvider Protocol (the contract)
│   │   │   ├── factory.py    #     settings → concrete provider (one dispatch point)
│   │   │   └── adapters/     #     fake.py · ollama.py · gemini.py
│   │   ├── mail/             #   mail port + adapters (fake, gmail) for FR-02 auto-capture
│   │   ├── db/               #   SQLAlchemy engine, base, enums, ORM models
│   │   └── errors.py         #   domain errors (Validation/NotFound/Configuration/Provider)
│   ├── features/             # one folder per FR domain; features never import each other
│   │   └── <feature>/        #   intake · extraction · research · drafting · fit ·
│   │       ├── domain/       #     tracking · analytics · profile
│   │       │   ├── models.py #     pure dataclasses (no I/O)
│   │       │   └── rules.py  #     pure business rules
│   │       ├── application/
│   │       │   ├── ports/    #     outbound port Protocols (what the feature needs)
│   │       │   ├── use_cases/#     orchestration of domain + ports
│   │       │   └── prompts.py#     the LLM prompts for this feature  ← edit prompts here
│   │       └── adapters/
│   │           ├── inbound/http/   # FastAPI router + request/response schemas
│   │           └── outbound/       # Postgres repositories, web adapters, …
│   ├── orchestrator/         # the ONLY cross-feature seam (ADR-006): runs extract →
│   │                         # research → draft per message on a BACKGROUND task (own
│   │                         # fresh session), persists analysis_status; owns POST /messages
│   ├── alembic/              # database migrations (alembic upgrade head)
│   └── tests/                # pytest suite (unit + integration, fakes, no network)
└── web/                      # Next.js (App Router) · feature-based + atomic design
    ├── src/app/              # thin route shells only (server components)
    │   ├── setup/ new/ pipeline/ analytics/   # one folder per page; pipeline/[id] = detail
    │   └── layout.tsx page.tsx
    ├── src/features/         # the real UI lives here, one folder per domain
    │   └── <feature>/        #   profile · intake · tracking · drafting · analytics
    │       ├── api/          #     Server Actions (.actions.ts) + server reads (.queries.ts)
    │       ├── components/   #     atoms / molecules / organisms (atomic design)
    │       ├── types/        #     feature TS types
    │       └── lib/          #     feature-local helpers (labels, formatting)
    ├── src/shared/           # cross-cutting UI (ui/ primitives, AppNav, lib/api.ts)
    └── e2e/                  # Playwright specs (smoke + the four journeys)
```

**Where things live (quick map):**

- **An HTTP endpoint** → a feature's `adapters/inbound/http/router.py` (or the
  orchestrator's router for `POST /messages`). Mapped to HTTP status by the handlers
  in `app/main.py`.
- **A business rule / pipeline behavior** → the feature's `domain/` (pure rules) and
  `application/use_cases/` (orchestration). Cross-feature flow → `orchestrator/`.
- **Which concrete adapter backs which port** → `app/composition.py`. Nothing else
  wires dependencies.
- **An LLM prompt** → that feature's `application/prompts.py`.
- **A UI page** → a thin shell in `src/app/<route>/page.tsx` that composes a feature
  organism; the logic is in `src/features/<feature>/`.

Architecture in depth: **modular monolith**, **hexagonal (ports & adapters)**,
**feature-based** (one feature per FR domain), **asynchronous background pipeline**
with a persisted `analysis_status` the UI polls
([ADR-006](../docs/03-governance/decisions/ADR-006-ARCH-synchronous-pipeline.md)),
**single-user / local / no-auth** ([ADR-010](../docs/03-governance/decisions/README.md)).
The backend is the sole database writer. See [`../docs/02-architecture`](../docs/02-architecture/application-architecture.md).

---

## Extending

### Add an LLM provider (FR-14 / ADR-001)

The provider is an open/closed seam — adding one is two steps, no other code changes:

1. **Implement the port.** Add `backend/shared/llm/adapters/<name>.py` with a class
   satisfying the `LLMProvider` Protocol in `shared/llm/port.py` (an async
   `generate(prompt, *, system=None, temperature=0.2, max_tokens=None) -> str`). Use
   an existing adapter (`ollama.py` for a no-key HTTP model, `gemini.py` for a
   key-bearing API) as a template.
2. **Add one branch** to `build_llm_provider` in `shared/llm/factory.py` mapping your
   `LLM_PROVIDER` value to the new adapter (read a key via `_require_api_key` if it
   needs one). Set `LLM_PROVIDER=<name>` (and any key) in `.env`.

### Change a prompt

Each AI step keeps its prompt in the feature's `application/prompts.py`:

- extraction → `features/extraction/application/prompts.py`
- research → `features/research/application/prompts.py`
- drafting → `features/drafting/application/prompts.py`
- intake relevance classification → `features/intake/application/prompts.py`

Edit the prompt builder; the use-case and tests pick it up. Extraction and intake
prompts are schema-constrained (the output is validated; invalid JSON triggers one
retry), so keep the requested JSON shape intact.

### Add or replace the experience CV

The active CV grounds every tailored draft. Upload one via the web **Setup** page
(`/setup`) or `POST /profile` (multipart, field name `file`; PDF / Markdown / text).
The newest upload becomes the single active profile (FR-01). Goals are set on the same
page or via `PUT /goals`.

### Add a feature (hexagonal pattern)

Each FR maps to a feature folder. To add one, mirror an existing feature
(`features/analytics` is a small, clean example):

1. `domain/` — pure models + rules (no I/O).
2. `application/ports/outbound.py` — Protocols for what the feature needs (repos, etc.).
3. `application/use_cases/` — the orchestration; depends only on ports.
4. `adapters/outbound/postgres/` — concrete repositories implementing the ports.
5. `adapters/inbound/http/` — a FastAPI `router.py` + `schemas.py`.
6. Wire it in `app/composition.py` and include the router in `app/main.py`.

Features must not import each other; any cross-feature flow belongs in `orchestrator/`
([ADR-003](../docs/03-governance/decisions/README.md)). On the web side, follow the
**feature-based + atomic design** layout: keep `src/app/<route>/page.tsx` a thin shell
and put components/actions/queries/types under `src/features/<feature>/`.

---

## Gmail setup (optional)

Gmail auto-capture (FR-02) is **optional** — manual paste (`/new`) is the primary,
always-available intake. Auto-capture polls a mailbox **read-only**
([ADR-007](../docs/03-governance/decisions/README.md)) and classifies each new message
(FR-04) before capturing recruitment ones.

Gmail is connected **from the Settings UI** at runtime with a pure **Connect Gmail**
button — no file mounting, no pasting ([ADR-013](../docs/03-governance/decisions/README.md)).
The one unavoidable step is registering an OAuth client in Google Cloud; that client then
lives in `.env` (set once). One-time setup:

1. **Google Cloud (once).** In Google Cloud Console: **enable the Gmail API**; configure
   the **OAuth consent screen** (External, and add yourself as a **test user**); then
   create an **OAuth client of type "Web application"** and register the redirect URI
   `http://localhost:8000/settings/gmail/callback` (or whatever you set
   `GMAIL_OAUTH_REDIRECT_URI` to). The scope is read-only (`gmail.readonly`).
2. **Put the client in `.env`.** From that OAuth client, set `GMAIL_OAUTH_CLIENT_ID` and
   `GMAIL_OAUTH_CLIENT_SECRET` in `code/.env`, then restart the `api` service. These
   secrets stay in `.env` and are never stored in the database.
3. **Connect in the app.** Open **Settings** and click **Connect Gmail** (a pure button —
   nothing to paste). You'll be redirected to Google to consent; on success you return to
   Settings showing **connected**. Only the authorized-user token is stored on the settings
   row, and it is **never returned by the API** (`GET /settings` exposes only
   `gmail_client_set` / `gmail_connected`).
4. **Disconnect** clears the token. Trigger a poll with `POST /intake/poll`. When Gmail is
   **not** connected, polling returns **503** ("Gmail is not configured; … or use paste
   intake") — by design, not an error.

### Sync progress & flexible backfill (FR-02 / ADR-014)

Once connected, two complementary flows keep your pipeline current:

- **Incremental sync with a progress bar.** The dashboard **Sync Gmail** button starts a
  **background** sync via `POST /intake/sync/start` (it returns immediately) and then
  polls `GET /intake/sync/progress`, showing a progress bar of `processed / found`
  messages — determinate once the mailbox has been read, indeterminate while it is. The
  store is process-local (one in-memory snapshot, ADR-010), mirroring the SET-2
  background-pull progress. The **blocking** `POST /intake/poll` (returns the counts
  inline) is still available for scripts/tests. A Gmail-not-connected / auth error during
  a background sync is **recorded on the progress snapshot** (not a request-time 503) so
  the UI surfaces it.
- **Repeatable, depth-configurable history backfill.** The first-sync **Import your Gmail
  history** card (50 / 100 / 1000) is joined, *after* the first sync, by a **Fetch more
  Gmail history** card (10 / 50 / 200, or a custom N) that runs the same staged
  `load → triage → analyze` flow and can be run **again and again** to reach further back.
  The staged load fetches the most-recent N threads and is idempotent (already-imported
  threads are skipped), so each run goes deeper into history without duplicating what's
  already tracked.

> `GMAIL_CREDENTIALS_PATH` / `GMAIL_TOKEN_PATH` are **legacy and unused** — the token now
> lives on the settings row, not a mounted file.

---

## Hand-over

**Owner / maintainer:** the project author (Mikhail Skarakhodau). This is a course +
portfolio project; there is no separate operations team.

### Known limitations (by design, v1)

- **Single-user, no authentication** — anyone who can reach the ports has full access.
  Do **not** expose it on a public network without adding auth
  ([ADR-010](../docs/03-governance/decisions/README.md)).
- **Local-only** — designed to run on your machine via Docker Compose; there is no
  cloud deployment, no multi-tenant story, and the database holds one user's data.
- **Gmail auto-capture is optional** and read-only; paste is the primary intake.
- **Web research is best-effort** — it uses free DuckDuckGo HTML results (no paid
  search API, NFR-01), so a research brief can be thin or empty for an obscure company;
  the pipeline still drafts a reply (research is non-blocking, NFR-04).
- **Draft/extraction quality depends on the chosen LLM.** On the default `fake`
  provider there are no real extractions/drafts at all (graceful degradation); quality
  scales with the model you configure (`ollama` / `gemini`).
- **The app never sends anything itself.** "Mark as sent" logs an outbound reply you
  send on your own channel (FR-15) — there is no auto-send in v1.

### Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `docker compose up` fails immediately / "cannot connect to the Docker daemon" | Docker Desktop isn't running. Start it, then retry. |
| Port already allocated (3000 / 8000 / 5432) | Another process holds the port. Stop it, or remap in `docker-compose.yml` (e.g. `"3001:3000"`) and use the new port. |
| A new API route returns 404 on Windows | The uvicorn `--reload` file-watcher can miss changes on Windows bind mounts. `docker compose restart api` (and `docker compose restart web` after adding a web route) picks them up. |
| Startup error mentioning a missing API key / unknown provider | Provider misconfig (FR-14). The `ConfigurationError` names the fix — set the key referenced by `LLM_API_KEY_REF`, or correct `LLM_PROVIDER`. The `fake` provider needs nothing. |
| `relation "…" does not exist` / empty DB errors | Migrations haven't run. `docker compose run --rm api alembic upgrade head`. |
| `POST /intake/poll` returns 503 | Gmail isn't configured. Expected unless you set up [Gmail](#gmail-setup-optional); use paste intake instead. |
| Research briefs are sparse | Free web research is best-effort (see limitations). Not a bug; drafting still proceeds. |
| Want a clean slate | `docker compose down -v` drops the `pgdata` volume; re-run migrations on next up. |

---

*v1 is single-user, local, and not intended for public hosting without authentication
([ADR-010](../docs/03-governance/decisions/README.md)).*
