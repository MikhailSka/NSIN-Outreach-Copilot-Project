# ADR-006: Asynchronous Background Pipeline with Persisted Analysis Status (No Broker)

**Status:** Accepted (amended 2026-06-19 — supersedes the original synchronous-per-request stance)

## Decision

The capture → extract → research → draft → log pipeline runs **asynchronously on an in-process
background task**, off the request that ingests the message. `POST /messages` (and the re-analyze
endpoint) persist the conversation, set its **`analysis_status`** to `"analyzing"`, schedule the
pipeline (`asyncio.create_task`), and return immediately. The background task runs the pipeline over
its **own fresh DB session**, then persists the final status (`"ready"`, or `"failed"` only on an
infrastructure-level crash). The UI reflects the persisted status on **any** page load and
live-updates by polling `GET /conversations/{id}/analysis-status`.

We still **do not** introduce a message broker or task queue (Celery/Redis) in v1 — the background
work is a plain `asyncio` task, the same fire-and-forget pattern already used for the Ollama model
pull (`StartPullModel`). A lightweight **scheduled poller** still fetches Gmail.

> **Amends the original decision.** v1 originally ran the pipeline *synchronously inside the ingesting
> request*. That blocked the request for the full LLM/web duration (seconds to minutes), which made
> the capture UI feel hung and coupled the user's request to the slow AI calls. The capture latency,
> not throughput, is what drove this change.

## Context

v1 is single-user at low volume (~10 messages/week, [[architecture-vision]] §1). The per-message
target is [[NFR-03-performance]] (< 5 min/message), but a *multi-minute synchronous request* is poor
UX even when it meets that budget. Returning the conversation immediately and surfacing progress is
the usability win ([[NFR-05-usability]]). A broker would solve this too, but adds infrastructure and
operational weight that conflicts with simplicity and the no-extra-cost / no-extra-services posture
([[NFR-01-cost]], [[NFR-08-portability]]); an in-process `asyncio` task gives us the responsiveness
without any of that. Graceful degradation ([[NFR-04-reliability]]) is unchanged: the captured
conversation + verbatim message are persisted before the pipeline runs and are never rolled back.

## Consequences

**Positive**
- Capture returns immediately — the request no longer blocks on the slow LLM/web calls.
- Status is **persisted**, so any page load (after navigation, refresh, or on another tab) already
  reflects `"analyzing"` / `"ready"` / `"failed"` without re-triggering work.
- Still no broker: far fewer moving parts; trivial to run, demo, and reason about. Async I/O inside
  the task overlaps the slow waits exactly as before.
- Graceful degradation is preserved (NFR-04): a degraded stage still leaves the conversation/message
  intact and fabricates nothing.

**Negative**
- The UI must **poll** for completion (a ~2s `GET …/analysis-status` watcher) — there is no push/SSE
  in v1. Acceptable at this volume and concurrency.
- The background task is **process-local**: if the app restarts mid-run the in-flight task is lost and
  the row stays `"analyzing"` until the user triggers a re-analyze. Acceptable for a single-user, local
  install (see [[ADR-010-SEC-no-auth-v1]] for the single-user/local framing); there is no multi-worker
  deployment where the task could be orphaned on one worker while another serves the UI.
- A successful run and the request's own `"analyzing"` write are two separate transactions; the request
  commits `"analyzing"` first (the task only starts once the handler yields), so there is no lost-update
  race in practice at this concurrency.

**Neutral**
- `"failed"` is reserved for an infrastructure-level crash (e.g. the DB/session itself failing); the
  pipeline's own stage failures degrade to `"ready"` with partial artefacts, as before.
- Scaling to high volume or multi-user would warrant a real queue + a durable status/worker model — a
  v2+ concern (see [[roadmap]]).

## Alternatives Considered

**Keep it synchronous (the original v1 decision)** — Pros: simplest possible; no status column, no
polling. Cons: the request blocks for the entire pipeline, so the capture UI hangs for seconds–minutes.
Why rejected now: poor usability for the exact action users perform most.
**Task queue (Celery + Redis)** — Pros: durable background processing, retries, survives restarts. Cons:
extra services, setup, and cost for no v1 benefit at this volume. Why rejected: overkill; an in-process
`asyncio` task is enough.
**Server-Sent Events / WebSocket push instead of polling** — Pros: instant UI update, no poll traffic.
Cons: more moving parts (long-lived connections, reconnection) for a ~10-message/week single user. Why
rejected: a 2s poll is simpler and sufficient; revisit with the queue in v2+.

## Related Documentation
- [[NFR-03-performance]] · [[NFR-04-reliability]] · [[NFR-05-usability]] — the perf/reliability/UX drivers
- [[ADR-010-SEC-no-auth-v1]] — the single-user/local framing that makes a process-local task acceptable
- [[FR-02-email-auto-capture]] — the scheduled poller (its own pipeline run is unchanged)
- [[roadmap]] — queue/scaling + push updates are a v2+ item

<!--
@meta
id: ADR-006-ARCH
domain: architecture
scope: global
tags: [pipeline, asynchronous, background-task, analysis-status, polling, no-broker, poller, simplicity]
status: accepted
date: 2026-05-31
amended: 2026-06-19
supersedes: []
superseded-by: null
-->
