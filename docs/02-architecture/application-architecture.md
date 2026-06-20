# Application Architecture — Outreach Copilot

**TOGAF Phase C (Application) · C4 model · Status: Draft · 2026-05-31**

The shape follows the accepted decisions: FastAPI backend + Next.js frontend over REST/JSON
([[ADR-002-ARCH-fastapi-backend-nextjs-frontend]]), a modular monolith with hexagonal ports
([[ADR-003-ARCH-modular-monolith-hexagonal]]), feature modules per FR domain
([[ADR-004-ARCH-feature-based-organization]]), all packaged with Docker Compose
([[ADR-008-INFRA-docker-compose-packaging]]). Diagrams are Mermaid (render inline).

## L1 — System Context
*Audience: anyone. What is it, who uses it, what it depends on.*

```mermaid
C4Context
    title System Context — Outreach Copilot
    Person(seeker, "Job Seeker", "Head-hunted / actively searching; the single user")
    System(oc, "Outreach Copilot", "Local AI assistant: capture, research, draft, and track recruiter outreach")
    System_Ext(gmail, "Gmail", "User's mailbox — inbound recruiter email")
    System_Ext(web, "Free web sources", "Company & job-posting research")
    System_Ext(llm, "LLM provider", "Existing subscription or local model")
    Rel(seeker, oc, "Pastes/reviews messages, manages pipeline", "Local web UI")
    Rel(oc, gmail, "Reads recruiter mail (read-only)", "Gmail API / OAuth")
    Rel(oc, web, "Fetches company/role info", "HTTPS")
    Rel(oc, llm, "Extraction, research, drafting", "API / local")
```

## L2 — Container
*Audience: engineers. The moving parts and how they talk. Everything runs locally under Docker Compose.*

```mermaid
C4Container
    title Container — Outreach Copilot
    Person(seeker, "Job Seeker")
    System_Boundary(oc, "Outreach Copilot (local · Docker Compose)") {
      Container(web, "Dashboard", "Next.js", "Pipeline list/detail, analytics, draft review/edit")
      Container(api, "Backend", "FastAPI / Python", "AI pipeline, domain modules, REST API; the only DB writer")
      ContainerDb(db, "PostgreSQL", "Postgres 16", "Conversations, messages, AI artifacts, stage history")
    }
    System_Ext(gmail, "Gmail")
    System_Ext(websrc, "Free web sources")
    System_Ext(llm, "LLM provider")
    Rel(seeker, web, "Uses", "HTTPS (localhost)")
    Rel(web, api, "Reads & commands", "REST/JSON")
    Rel(api, db, "Reads/Writes", "SQL")
    Rel(api, gmail, "Polls recruiter mail (read-only)", "Gmail API")
    Rel(api, websrc, "Researches company/role", "HTTPS")
    Rel(api, llm, "Extract / research / draft", "API or local")
```

## L3 — Component (Backend)
*Audience: developers on the backend. Feature modules + the orchestrator + hexagonal ports & adapters.*

```mermaid
C4Component
    title Component — Backend (FastAPI)
    Container_Boundary(api, "Backend (FastAPI)") {
      Component(rest, "REST API", "FastAPI routers", "Endpoints the dashboard calls")
      Component(orch, "Pipeline Orchestrator", "Python", "Runs extract→research→draft per message on a background task (own fresh session); persists analysis_status")
      Component(intake, "Intake", "feature", "Paste + Gmail poller + relevance gate (FR-02/03/04)")
      Component(extract, "Extraction", "feature", "AI structured extraction (FR-05)")
      Component(research, "Research", "feature", "Company + position brief (FR-06)")
      Component(draft, "Drafting", "feature", "Reply draft + fit/gap flags (FR-07/08)")
      Component(track, "Tracking", "feature", "Conversations, stages, dedupe (FR-09/10/11)")
      Component(analytics, "Analytics", "feature", "Funnel, conversion, time-saved (FR-13)")
      Component(llmport, "LLM Port + adapters", "hexagonal", "claude / ollama / gemini (ADR-001)")
      Component(mailport, "Mail Port + adapter", "hexagonal", "Gmail API (ADR-007)")
      Component(webport, "Web-Research Port + adapter", "hexagonal", "Free web fetch")
      Component(repo, "Repository Port + adapter", "hexagonal", "Postgres persistence")
    }
    ContainerDb(db, "PostgreSQL")
    System_Ext(gmail, "Gmail")
    System_Ext(websrc, "Free web sources")
    System_Ext(llm, "LLM provider")
    Rel(rest, orch, "Schedules pipeline (background task); polls analysis_status")
    Rel(rest, track, "Reads pipeline")
    Rel(rest, analytics, "Reads metrics")
    Rel(orch, intake, "Capture + classify")
    Rel(orch, extract, "Extract")
    Rel(orch, research, "Research")
    Rel(orch, draft, "Draft + flag")
    Rel(orch, track, "Persist conversation")
    Rel(intake, mailport, "Poll mail")
    Rel(extract, llmport, "Prompt")
    Rel(research, llmport, "Synthesize")
    Rel(research, webport, "Fetch sources")
    Rel(draft, llmport, "Generate")
    Rel(track, repo, "Read/Write")
    Rel(analytics, repo, "Aggregate")
    Rel(mailport, gmail, "Gmail API")
    Rel(webport, websrc, "HTTPS")
    Rel(llmport, llm, "API / local")
    Rel(repo, db, "SQL")
```

> The **frontend** mirrors these as Next.js features (`src/features/{intake,tracking,analytics,...}`) per
> [[ADR-004-ARCH-feature-based-organization]] and the mandatory `nextjs-frontend-developer` standard; it
> holds no business logic — it calls the REST API.

## Dynamic — handling an incoming message
*Two entry paths with **different trust**: a manual **paste** (the user vouches for it → skips the FR-04
gate) and an **auto-captured email** from the noisy inbox (must pass FR-04). They converge on one pipeline.
Capture is **non-blocking**: the request persists the conversation + verbatim message, marks it
`analyzing`, and returns immediately; the extract → research → draft pipeline runs on an **in-process
background task** and the dashboard **polls** `analysis_status` until it flips to `ready`/`failed`
([[ADR-006-ARCH-synchronous-pipeline]]).*

```mermaid
sequenceDiagram
    autonumber
    actor S as Seeker
    participant W as Dashboard (Next.js)
    participant A as Backend (FastAPI)
    participant T as Background task (asyncio)
    participant G as Gmail
    participant L as LLM provider
    participant R as Web sources
    participant D as PostgreSQL

    alt Manual paste (FR-03) — trusted
        S->>W: Paste recruiter message
        W->>A: POST /messages (source = paste)
        Note over A: User vouches for it — skip the FR-04 relevance gate
        A->>D: Persist conversation + verbatim message; set analysis_status = analyzing
        A->>T: Schedule pipeline (fire-and-forget)
        A-->>W: 201 conversation_id (returns immediately)
    else Auto-capture (FR-02) — noisy inbox
        A->>G: Poll new mail (scheduled, read-only)
        G-->>A: New message
        A->>L: Classify recruitment vs noise (FR-04)
        opt Not recruitment
            A->>D: Store in not-relevant bucket
            Note over A: Stop — excluded from the pipeline
        end
    end

    Note over T: Paste/re-analyze: scheduled task with its OWN fresh DB session. (Auto-capture runs the same stages inside the already-background scheduled poll.)
    T->>L: Extract structured data (FR-05)
    T->>R: Research company + job link (FR-06)
    T->>L: Synthesize brief, draft reply, fit flags (FR-06/07/08)
    T->>D: Persist extraction + brief + draft + flags + stage_event; set analysis_status = ready
    Note over T,D: Any stage may degrade (NFR-04) — conversation + message are never rolled back

    loop While analyzing (~2s poll)
        W->>A: GET /conversations/{id}/analysis-status
        A-->>W: { status }
    end
    Note over W: On ready/failed, the dashboard refreshes (badge clears / shows artefacts)

    S->>W: Review/edit, mark sent (FR-15)
    W->>A: Append outbound message
    A->>D: Store outbound, clear needs_response, advance stage
```

## Asynchronous pipeline pattern (background task · persisted status · UI polling)
*The mechanism behind the non-blocking capture above ([[ADR-006-ARCH-synchronous-pipeline]]).*

The pipeline runs **off the ingesting request** so capture stays instant:

1. **Persist + mark, then return.** `POST /messages` (and the re-analyze endpoint `POST
   /conversations/{id}/analyze`) persist the conversation + verbatim message, set
   `conversations.analysis_status = "analyzing"` in the request's own transaction, schedule the pipeline,
   and return immediately (201 / 202). The separate on-demand `POST /conversations/{id}/research` stays a
   synchronous action.
2. **Run on a background task with a fresh session.** The pipeline runs as an in-process `asyncio` task
   (a strong reference is held so it isn't garbage-collected). A background task **must not** borrow the
   request-scoped DB session (which closes when the request ends), so it opens its **own** session and
   resolves the LLM provider from the settings row exactly as the request path does — so a runtime provider
   switch (FR-14) is honoured. The same fire-and-forget pattern drives the Ollama model pull
   ([[ADR-011-INFRA-in-app-ollama-management]]).
3. **Persist the final status.** On completion the task writes `analysis_status = "ready"`. `"failed"` is
   reserved for an **infrastructure-level** crash (e.g. the DB/session itself failing); the pipeline's own
   stage failures degrade to `"ready"` with partial artefacts (graceful degradation, [[NFR-04-reliability]]),
   never rolling back the captured conversation/message.
4. **The UI reflects status on any load and polls to live-update.** Because the status is **persisted**,
   any page load (after navigation, refresh, or another tab) already shows `analyzing` / `ready` / `failed`.
   A lightweight watcher polls `GET /conversations/{id}/analysis-status` (~2s) and refreshes the
   list/detail when the status flips, so an "Analyzing…" badge clears on its own. The list read-model and
   conversation reads both expose `analysis_status`.

**Process-local caveat** (acceptable for a single-user/local install, [[ADR-010-SEC-no-auth-v1]]): the task
lives only in this process. If the app restarts mid-run the in-flight task is lost and the row stays
`"analyzing"` until the user triggers a re-analyze; the captured conversation + message are never lost.

## Conversation stage lifecycle (inbound, v1)
*The pipeline states behind the funnel ([[FR-10-pipeline-stages-direction]], [[FR-13-analytics-metrics]]).*

```mermaid
stateDiagram-v2
    [*] --> new
    new --> researching: auto research
    researching --> replied: reply sent
    replied --> in_conversation
    in_conversation --> interview
    interview --> offer
    offer --> closed
    closed --> [*]
    note right of closed
      Outcome = won | lost.
      Any active stage may also move to closed (lost).
    end note
```

## Element catalogue (brief)

| Element | Tech | Responsibility |
|---------|------|----------------|
| Dashboard | Next.js | All UI: list, detail, analytics, draft review — no business logic |
| Backend | FastAPI | Pipeline + domain modules + REST API; sole DB writer |
| PostgreSQL | Postgres 16 | System of record ([[data-architecture]]) |
| Orchestrator | Python | Sequences the per-message pipeline on a background task; persists `analysis_status` ([[ADR-006-ARCH-synchronous-pipeline]]) |
| Feature modules | Python | One per FR domain; never import each other |
| Ports & adapters | Python | LLM/mail/web/DB isolated for swap + test ([[ADR-003-ARCH-modular-monolith-hexagonal]]) |

## Related Documentation
- [[ADR-002-ARCH-fastapi-backend-nextjs-frontend]] · [[ADR-003-ARCH-modular-monolith-hexagonal]] · [[ADR-004-ARCH-feature-based-organization]] · [[ADR-006-ARCH-synchronous-pipeline]] — the decisions drawn here
- [[ADR-011-INFRA-in-app-ollama-management]] — the in-app engine/model management that shares the background-task pattern
- [[NFR-04-reliability]] — graceful degradation the background pipeline preserves
- [[data-architecture]] — the schema the Repository port reads/writes (incl. `analysis_status`)
- [[01-requirements/functional/README|Functional requirements]] — the FR domains the modules implement
