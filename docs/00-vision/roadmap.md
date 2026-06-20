# Roadmap & Product Evolution — Outreach Copilot

**TOGAF Phase E/F (lean) · Status: Draft · Forward-looking**

> This document separates **what we commit to for the course (v1)** from **where the product could
> go (v2 and beyond)**. v1 is the graded MVP and the only scope the functional requirements cover
> today. v2+ is a deliberate, staged hypothesis: keep it a personal tool until real, repeated use
> (and the market evidence in the [[market-research]] / business docs) justify productizing it.

## 0. Framing: a study case that wants to be a product

The course project is a genuine personal need: managing a high-volume, multi-channel recruiter
pipeline (see [[architecture-vision]]). But the same workflow — **research, reply, track, prepare,
reflect** — is what *every* in-demand IT professional and active job-seeker repeats by hand. The
author is effectively **studying the recruitment process** (courses, constant live practice, a
growing pool of peers with the same pain). The working hypothesis: **no single tool combines
outreach handling + pipeline analytics + interview prep + CV tailoring into one IT-focused
"job-hunt cockpit."** If that holds (to be validated in the business / market-research docs), there
is a real product here — and v1 is its honest, useful core.

**Evolution principles**
- **Earn each stage.** Productize only after the tool is something the author *actually keeps using*.
- **Local & free as long as possible** — privacy and 0-cost are features, not just constraints.
- **One domain first: IT.** That is where the author has the expertise to judge quality.
- **Every v2+ feature becomes a proper FR/NFR when scheduled** — this roadmap names them, it does
  not specify them.

---

## 1. v1 — Course MVP (committed) · *due 2026-06-20*

The inbound recruiter pipeline, for the author, local and free. This is exactly the current
functional set ([[01-requirements/functional/README|functional requirements]]):

- **Capture** — email auto-catch + manual paste (FR-02, FR-03)
- **Filter** — automatic recruitment-vs-noise gate (FR-04)
- **Understand** — AI extraction over messy input (FR-05)
- **Research** — company + position brief, agency/client aware (FR-06)
- **Draft** — tailored reply with a content spec (FR-07)
- **Judge fit** — goal/gap highlighting, never auto-reject (FR-08)
- **Track** — full-thread conversation tracker + needs-response queue (FR-09–FR-11)
- **See** — Next.js dashboard + before/after analytics (FR-12, FR-13)
- **Run anywhere** — pluggable LLM provider; review & send-assist (FR-14, FR-15)

**Exit criteria:** end-to-end handle < 5 min, demoable on realistic data, maintenance docs + risk
table + Canvas complete (see [[task-brief]]).

---

## 2. v2 — Personal "job-hunt cockpit" (still local, still just for me)

Same boundaries (local, free, single-user), broader workflow. Each item is a future FR cluster:

| Feature | What it adds | Why |
|---|---|---|
| **Call-transcript ingestion** | Paste/import a screening- or technical-call transcript (e.g., from **Krisp**); AI checks it belongs to a recruiter conversation, attaches it to the thread, and optionally summarizes/analyzes it | Calls are where the real signal is; today that context is lost after the meeting |
| **Bulk / AI-assisted import** *(moved out of v1)* | Import the existing ~90-entry Markdown tracker, Excel/CSV, or pasted history; AI parses to conversations; quick-add form | Migrate past pipeline + stats without re-typing; the reason the old manual file was abandoned |
| **Outbound workflow** | The "we apply / we reach out first" direction (reserved in [[FR-10-pipeline-stages-direction]]) | Cover the half of job-hunting that isn't inbound |
| **Common-questions → content** | Mine recurring recruiter/interview questions across conversations and transcripts into a reusable answer/content bank | Stop re-answering the same questions from scratch |
| **CV guidance (basic)** | Simple, rule-based suggestions to tailor the CV/profile per role | Closes the loop between an opportunity and the application asset |

**Exit criteria for v2:** the author uses it weekly for a full search cycle without falling back to
manual notes.

---

## 3. v3+ — Product vision: an all-in-one IT job-hunt copilot

Only if v2 proves sticky **and** the market gap is confirmed. The combined surface:

- **Inbound + outbound outreach** handling (v1 + v2)
- **Pipeline & analytics** — funnel, conversion, channel ROI, time saved
- **Interview preparation** — company/role-specific prep, question bank from real transcripts, mock-Q&A
- **CV / profile tailoring** — per-role assets grounded in a single experience source
- **Knowledge base** — everything learned about a company/recruiter in one place

**Target users (IT first):** active switchers, in-demand seniors fielding inbound, and bootcamp/
career-changers who need structure. **Why now:** cheap/local LLMs make per-message research free;
the workflow is universal but currently stitched together from 4–5 disconnected tools.

**Open questions to resolve before any productization** (→ [[market-research]] / business docs):
- Who already covers parts of this (trackers, CV tools, interview-prep, CRMs) and does anyone
  combine them?
- Which slice is most painful / least served?
- What is the smallest sellable wedge — and does it stay local/private, or require a hosted model?

---

## 4. What is intentionally **not** on the roadmap (yet)
- Multi-tenant / team features · external ATS/CRM sync · automatic sending · non-IT verticals.
  These are not ruled out forever — they are simply not justified until the core is validated.

## Related Documentation
- [[architecture-vision]] — the v1 problem, scope, and value
- [[task-brief]] — the course definition of done for v1
- [[01-requirements/functional/README|Functional requirements]] — the v1 scope in detail
- [[market-research]] — competitive landscape & product-gap evidence
