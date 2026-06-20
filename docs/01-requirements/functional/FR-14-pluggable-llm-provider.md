# FR-14: Pluggable LLM Provider

## Overview
- **ID**: FR-14
- **Epic**: H · System / configuration
- **Status**: Draft
- **Priority**: Must

## User Story
As the operator of the tool, I want to switch the LLM provider via configuration so that I control cost and privacy without changing code.

## Business Context
The project is bound to **no additional cost** and **local-first privacy** ([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]]). Meeting both means being able to run on the user's **existing subscription**, a **local** model (Ollama), or a cloud model (Gemini) interchangeably. A single provider abstraction also keeps the codebase clean and is part of the maintainability story for the rubric.

## Functional Description
All LLM calls (relevance filtering FR-04, extraction FR-05, research synthesis FR-06, drafting FR-07) go through **one provider interface**. The active provider and model are set in configuration; switching requires no code change and does not alter application behavior. The default configuration adds **no new cost** (it uses the user's existing subscription or a local model).

The provider, model, keys, and the local-model engine are **configurable at runtime from the Settings page** — not only via environment variables — and the change takes effect without a restart (the active settings are read from a single `app_settings` row each call). This runtime surface covers:

- **Provider, model & keys.** Choose the global provider (`ollama` / `gemini`, plus the keyless `fake` default) and model, and store an optional cloud key. Keys are write-only over the API — the masked `GET /settings` exposes only `*_key_set` booleans, never the secret. A **Test connection** probe reports `{ok, provider, model, error}`. An inline **"how to get an API key"** helper sits under the Gemini key field.
- **In-app local-model management (Ollama).** Start the bundled engine, then **discover and download a model from one control**: a single field both searches a curated, server-side catalog (results with per-size download buttons) and accepts an exact tag to pull. Downloads run in the background with live progress that survives navigation. A **GPU/CPU device** selector chooses how the engine runs. The mechanics of engine start, the catalog, the streaming pull, and the device live in [[ADR-011-INFRA-in-app-ollama-management]].
- **Per-action overrides.** The global `{provider, model}` is the default; each AI action (`filter` / `extract` / `research` / `draft` / `ai_edit`) may **override** its own provider, model, or prompt template. An empty override map reproduces the single-global-provider behaviour exactly. An **"Apply to all actions"** action pins the currently chosen global provider+model onto every per-action override at once.
- **Ad-hoc per-action model override.** Beyond the persisted per-action config, each reanalyze / research / regenerate action accepts an optional `{provider, model}` parameter to run THAT SINGLE PASS on a chosen model, surfaced in the UI as a searchable split-button on the action button. This is a one-time override and does not persist to the per-action config.

## Data Requirements

Persisted on the single `app_settings` row (the runtime LLM configuration):

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `provider` | enum | Yes | fake \| ollama \| gemini | Active global backend |
| `model` | string | Yes | provider-valid id | Global model selection |
| `params` | object | No | temperature, max_tokens… | Tuning |
| `api_key_ref` | string | No | **env var name**, not the secret | Secret indirection (env default) |
| `gemini_api_key` | string \| null | No | stored write-only; never returned | Optional runtime cloud key |
| `ollama_base_url` | string | Yes | URL | Local Ollama server address |
| `ollama_device` | enum | Yes | gpu (default) \| cpu | Engine compute device ([[ADR-011-INFRA-in-app-ollama-management]]) |
| `action_config` | object \| null | No | sparse map `action_id → {provider?, model?, prompt?}` | Per-action overrides; `{}`/null = use the global default |

Endpoints backing the runtime surface: `GET`/`PUT /settings` (masked read / partial update), `POST /settings/test` (probe), `POST /settings/clear-key` (clear a stored cloud key); model management `GET /settings/models/available` (aggregates selectable models across all connected providers for the per-action model dropdown), `GET /settings/ollama/catalog`, `POST /settings/ollama/pull` (+ `…/pull/progress`, `…/pull/active`), `POST /settings/ollama/remove`, `POST /settings/ollama/start`.

Each reanalyze / research / regenerate action accepts an optional `{provider, model}` to run THAT SINGLE PASS on a chosen model, surfaced in the UI as a searchable split-button (the dropdown ▾ on the action button) — this is **ad-hoc per-action model override**, beyond the persisted per-action config.

## Business Rules
- A single interface (e.g., `generate` / `extract`) is implemented per provider; adding a provider = implementing that interface only.
- Switching provider needs **config only**, and can be done at **runtime** from Settings (no restart) — the active settings are read per call from the `app_settings` row.
- The **default** config adds **no new spend** (the user's existing subscription, or local Ollama). The empty `action_config` and the GPU default both preserve the €0 / local-first posture.
- Secrets are never stored in source or config files — only an env-var **reference** is configured ([[NFR-02-privacy-confidentiality]]). A runtime-stored cloud key is held write-only and **never returned** by the API (masked `*_key_set` booleans only).
- A **partial** settings update never wipes a stored key: a blank/omitted key on `PUT /settings` leaves the stored value intact.
- Per-action overrides are **sparse**: an action overrides only the keys it sets; unset keys inherit the global default. **Apply to all actions** writes the chosen global provider+model onto every action's override in a single update.
- `ollama_device` defaults to `gpu`; changing it recreates the engine container so the choice takes effect, and it **supersedes** the legacy `OLLAMA_DEVICE` env var ([[ADR-011-INFRA-in-app-ollama-management]]).

## Acceptance Criteria
- Given a provider change in config, when the app runs, then all LLM calls route to that provider with identical app behavior.
- Given a provider/model change saved in Settings, when the next AI call runs, then it uses the new provider/model **without an app restart**.
- Given a missing/invalid provider, when starting, then a clear configuration error is raised.
- Given the default config, when running end-to-end, then **no new cost is incurred** (existing subscription or local model).
- Given a new provider implementation, when it satisfies the interface, then it works without other code changes.
- Given a per-action override set for one action, when that action runs, then it uses the override while every other action keeps the global default; given **Apply to all actions**, then all actions adopt the chosen global provider+model.
- Given an ad-hoc per-action model override passed to a research / regenerate action, when the action runs, then it uses the chosen model for THAT PASS only and does not update the persisted config.
- Given `GET /settings/models/available`, when called, then it returns the full set of selectable models across all connected providers (local Ollama + Gemini if a key is set).
- Given an Ollama model pulled from Settings (catalog or exact tag), when the download runs, then progress is shown and the model becomes selectable; navigating away and back **re-attaches** to an in-flight download.
- Given the device set to GPU or CPU, when the engine is (re)started, then it runs on the chosen device.

## Error Scenarios
- Provider unreachable at runtime → fall back per [[FR-07-tailored-reply-draft]] / reliability NFR; surface if no fallback. **Test connection** reports `{ok:false, error}` rather than failing the page.
- Missing API key (for a cloud provider) → clear startup error naming the env var (env path); the masked Settings indicator shows the key as unset.
- Local model not installed → actionable message (how to pull/run it); the in-app catalog + exact-tag download is the in-UI remedy.
- Engine/model operation fails (unreachable Ollama, bad tag, Docker error) → a structured `{ok:false, error}` (or an `unknown`/inactive progress row), never a 500 ([[ADR-011-INFRA-in-app-ollama-management]]).

## Related Documentation
- [[FR-04-outreach-pre-filter]], [[FR-05-structured-extraction]], [[FR-06-company-position-research-brief]], [[FR-07-tailored-reply-draft]] — all consumers (each is also a per-action override target)
- [[NFR-01-cost]] · [[NFR-02-privacy-confidentiality]] · [[NFR-07-maintainability]] — cost, privacy, maintainability
- [[ADR-001-INT-llm-provider-and-tooling]] — the tool-selection decision
- [[ADR-011-INFRA-in-app-ollama-management]] — in-app engine start, model catalog/download, GPU/CPU device

<!--
@meta
id: FR-14
domain: system
roles: [operator, job-seeker]
tags: [llm, provider, pluggable, config, cost, privacy, model-management, ollama, device, per-action]
related-services: [llm-provider]
status: draft
-->
