# ADR-011: In-App Ollama Engine & Model Management (Start, Curated Catalog, Streaming Pull, GPU/CPU Device)

**Status:** Accepted

## Decision

The local **Ollama** engine and its models are managed **from inside the app** (the Settings page), not
only from the host shell. The backend exposes the operations the dashboard drives:

- **Start the engine.** `POST /settings/ollama/start` boots the bundled `ollama/ollama` container via the
  Docker socket mounted into the API container, waits until it answers, and returns the in-network base
  URL (`http://ollama:11434`) for the app to adopt.
- **Discover + download a model with one control.** A single field both (a) searches a **curated,
  server-side catalog** of popular library models (`GET /settings/ollama/catalog`) — each match offering
  per-size download buttons — and (b) accepts an **exact tag** (e.g. `qwen2.5:1.5b`) to pull directly.
  This replaces the earlier split between a separate "browse models" list and a free-text "download a
  model" box.
- **Stream download progress, and resume it.** `POST /settings/ollama/pull` starts the download on an
  **in-process background task and returns immediately** (no fixed timeout). The UI polls
  `GET /settings/ollama/pull/progress?model=` for live percent/bytes, and `GET /settings/ollama/pull/active`
  lets it **re-attach to an in-flight download after navigating away** and back.
- **Choose the compute device.** A persisted `ollama_device` setting (`"gpu"` default | `"cpu"`) decides
  how the engine container is started: GPU reserves every NVIDIA GPU for the container (equivalent to
  `docker run --gpus all`), CPU starts it with no device request. Changing the device **recreates** the
  container so the choice always takes effect. The persisted setting **supersedes** the legacy
  `OLLAMA_DEVICE` env var.

The streaming pull uses the **same fire-and-forget `asyncio` background-task pattern** as the
asynchronous conversation pipeline ([[ADR-006-ARCH-synchronous-pipeline]]) — a plain in-process task whose
live state lives in a process-local store, no broker or task queue.

## Context

The €0, local-first posture ([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]]) makes a **local Ollama
model** a primary provider for [[FR-14-pluggable-llm-provider]]. But making the user drop to a terminal to
`ollama serve`, `ollama pull`, and reason about GPU flags conflicts with the near-frictionless,
≤ ~10-minute first-run goal ([[NFR-05-usability]]) — especially for the live course demo. Bringing engine
start, model discovery/download, and device choice into the Settings UI keeps the local-model path usable
without leaving the app.

Two engineering constraints shaped the mechanics. First, a multi-gigabyte model pull is far too long to
hold an HTTP request open, so the download must run in the background with observable progress. Second, the
API runs **inside a container** and cannot start the host's `ollama serve` process; with the Docker socket
mounted it **can** start a sibling Ollama container on the Compose network, which is what the "Start
Ollama" button does ([[ADR-008-INFRA-docker-compose-packaging]]). The GPU/CPU choice is persisted (not env)
so it is changeable at runtime from the same screen as the rest of the LLM settings, like the provider
switch ([[ADR-005-DATA-postgresql-datastore]]).

## Consequences

**Positive**
- The local-model path is fully drivable from the UI: start the engine, find and pull a model, pick GPU or
  CPU — no shell, supporting the setup-time and usability targets.
- The download no longer blocks a request and has **no fixed timeout**; progress is visible and **survives
  navigation** (re-attaches via the active-pull endpoint).
- GPU users get accelerated inference by default; CPU-only machines have a first-class fallback, with the
  container recreated automatically on a device change.
- Reuses the ADR-006 background-task pattern — one mechanism for both long-running jobs, nothing new to run.

**Negative**
- The API container needs the **Docker socket** mounted to start the sibling engine — a deliberate local
  convenience that widens the container's authority. Acceptable for a single-user, local install
  ([[ADR-010-SEC-no-auth-v1]]); it must not be exposed on an untrusted host.
- Pull progress is **process-local**: an app restart mid-download loses the live progress (the bytes
  already fetched by Ollama are kept on its volume), and the user simply re-pulls. Acceptable at this scale.
- The curated catalog is a **hand-picked subset** of the Ollama library; a model outside it is still
  reachable via the exact-tag field, but the browse list is not exhaustive and needs occasional curation.

**Neutral**
- All engine/model operations are **best-effort and structured**: an unreachable engine, a bad tag, or a
  Docker failure returns `{ok: false, error}` (or an `unknown`/inactive progress row), never a 500.
- Pulling models consumes local disk; removal (`POST /settings/ollama/remove`) reclaims it.

## Alternatives Considered

**Shell-only (no in-app management)** — the user runs `ollama serve` / `ollama pull` and sets GPU flags
themselves. Pros: zero backend surface; no Docker-socket access. Cons: extra steps and terminal knowledge
at exactly the moment usability matters most (first run, demo). Why rejected: conflicts with the
near-frictionless setup goal.
**Blocking (synchronous) pull inside the request** — the original approach (a request held until the
download finished, capped by a fixed timeout). Pros: simplest; no progress store. Cons: a multi-gigabyte
pull hangs the request for minutes and a fixed cap can abort a legitimate large download. Why rejected:
poor UX and fragile; replaced by the background pull + progress polling.
**A task queue (Celery/Redis) for the pull** — Pros: durable, survives restarts. Cons: extra services and
operational weight for a single-user local tool. Why rejected: overkill — the in-process `asyncio` task
(the ADR-006 pattern) is sufficient.
**GPU/CPU as an env var only** — the prior `OLLAMA_DEVICE` env approach. Pros: no schema change. Cons: not
changeable from the UI and out of step with the runtime-configurable provider settings. Why rejected:
superseded by the persisted `ollama_device` setting, so the device sits beside the rest of the LLM config.

## Related Documentation
- [[FR-14-pluggable-llm-provider]] — Ollama as a local provider; engine/model/device are its runtime surface
- [[NFR-01-cost]] · [[NFR-02-privacy-confidentiality]] · [[NFR-05-usability]] — €0/local + setup-time drivers
- [[ADR-006-ARCH-synchronous-pipeline]] — the shared in-process background-task pattern (also drives the pull)
- [[ADR-008-INFRA-docker-compose-packaging]] — the Compose network + Docker socket the engine start relies on
- [[ADR-005-DATA-postgresql-datastore]] — `app_settings` holds the persisted `ollama_device` choice
- [[ADR-010-SEC-no-auth-v1]] — the single-user/local framing that makes the mounted Docker socket acceptable

<!--
@meta
id: ADR-011-INFRA
domain: infrastructure
scope: global
tags: [ollama, local-model, model-management, docker, gpu, cpu, device, background-task, streaming-pull, catalog]
status: accepted
date: 2026-06-19
supersedes: []
superseded-by: null
-->
