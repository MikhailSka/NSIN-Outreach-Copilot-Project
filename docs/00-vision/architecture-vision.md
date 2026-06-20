# Architecture Vision — Outreach Copilot

**TOGAF Phase A (lean) · Status: Draft · 2026-05-31**

> Business problem, vision, scope, and measurable goals. The business view (as-is/to-be) is
> folded in here (TOGAF Phase B, trimmed). The numbers in §1 are an **illustrative real-world
> case**, used to quantify the pain — not the boundary of the problem.

## 1. Problem (universal)

People in an active opportunity flow — being **head-hunted**, **job-searching**, or both —
receive a steady stream of recruiter and hiring outreach. That stream arrives across several
channels, and **email and LinkedIn are the two dominant ones**. Handling it well is genuinely
hard, for three compounding reasons:

1. **Fragmentation — no single source of truth.** Conversations are split across the inbox and
   LinkedIn (plus the occasional other channel). Nothing holds, in one place, *who* reached out,
   *for what role*, and *at what stage*.
2. **High per-message handling cost.** Responding *properly* to one message means researching
   the company (product, size, funding/news, role fit, comp benchmark) and writing a tailored,
   experience-grounded reply. That is slow and does not scale with volume.
3. **No memory, no metrics.** Without tracking you forget who was already contacted (duplicate or
   forgotten outreach), lose the thread on open conversations, and have **no analytics** on which
   channels, roles, or companies actually convert.

The result is a chaotic pipeline: high-potential opportunities get triaged away, answered late, or
handled with a low-effort reply — and there is no data to learn from.

**Illustrative case — one real pipeline** (the author's own, as a worked example to put numbers on the pain):

| Metric | Value |
|---|---|
| Recruiter messages / week | ~10 |
| Time to handle one *properly* (research-dominated) | ~1–2 h |
| Writing one tailored reply | ~5–10 min |
| Conversations that progress | ~33% |

At ~90 min per message, handling all ~10 properly is **~15 h/week** — infeasible alongside
full-time work. So most get triaged away. The case is representative: the busier and more
in-demand the person (senior engineers, active switchers, freelancers fielding inbound), the
worse the squeeze.

## 2. Vision

A **local-first, free-to-run** assistant that turns a scattered, manual inbox into a **managed,
measurable opportunity pipeline**. For every piece of outreach it:

1. **Captures** it — email auto-caught; LinkedIn (and anything else) pasted in.
2. **Understands** it — structured extraction of `{company, role, comp, asks…}`.
3. **Researches** the company — a short brief from free web sources.
4. **Drafts** a tailored reply — grounded in the user's own experience/CV document.
5. **Tracks** it — every contact, stage, and outcome persisted in a real database, with an
   **analytics dashboard** over the whole pipeline.

This collapses ~90 min/message to **~5 min** (review + light edit) and replaces "memory + scattered
notes" with metrics.

## 3. As-is vs To-be *(Phase B, trimmed)*

| Step | As-is (manual) | To-be (Outreach Copilot) |
|---|---|---|
| Catch the message | check inbox / LinkedIn ad hoc | Gmail auto-poll + paste fallback |
| Understand it | read, mentally parse | structured extraction to a schema |
| Research company | ~1–2 h manual | auto brief in seconds (free web) |
| Draft reply | ~5–10 min from scratch | tailored draft from the experience doc |
| Track / dedupe | memory / scattered notes | Postgres tracker + "already contacted?" |
| Learn from it | nothing | analytics dashboard (volume, funnel, conversion) |
| **Per message** | **~90 min** | **~5 min** |

## 4. Scope (v1)

**In:** email auto-catch (Gmail) + manual paste intake · classify/extract · company research
brief · reply draft grounded in an uploaded experience/CV doc · Postgres-backed contact &
conversation tracker · analytics dashboard.

**Out (v1):** LinkedIn in-app automation (no free/legal API) · auto-*sending* (the user reviews
and sends) · external CRM/ATS sync · multi-user / multi-tenant.

## 5. Primary user

A single professional managing their own opportunity pipeline (job-seeker and/or head-hunted).
v1 is single-user.

## 6. Constraints & principles

No *additional* cost (the LLM runs on an existing subscription or a local model; free web sources) · local-first & private (personal data stays on the
user's machine where possible) · **control-via-code** (Python pipeline, Next.js dashboard,
PostgreSQL store — chosen over no-code for control and as a portfolio piece) · pluggable LLM
provider (swap Claude / Ollama / Gemini behind one interface) · the demo must survive a flaky
network (recorded video as plan-B).

## 7. Goals & success criteria (measurable)

1. End-to-end handle (catch → brief → draft → logged) in **< 5 min**, with **no manual research**.
2. Draft is **sendable after light edits**.
3. **No additional** per-message cost — the LLM runs on an existing subscription or a local model; free web research. (Literal €0 is achievable on a free tier or local model.)
4. Tracker **prevents duplicate or forgotten** outreach.
5. Dashboard shows **pipeline metrics** (volume, stage funnel, conversion, channel mix).

## 8. Value

- Per-message cost **~90 min → ~5 min** (~95% reduction).
- Weekly: **~15 h → ~50 min** to engage the entire inflow.
- From no data to a **measured pipeline** — which channels, roles, and companies convert — so
  effort goes where it pays.
