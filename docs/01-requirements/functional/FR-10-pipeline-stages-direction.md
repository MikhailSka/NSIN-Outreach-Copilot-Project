# FR-10: Pipeline Stages + Direction

## Overview
- **ID**: FR-10
- **Epic**: F · Tracking
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want each conversation to move through clear stages so that I can see my funnel, know what's active, and measure conversion.

## Business Context
Stages turn a flat list into a pipeline and feed the funnel analytics (FR-13). There are **two workflows**: being **contacted** (inbound) and **applying / reaching out first** (outbound). v1 focuses on **inbound** — the project's framed problem — but the data model carries `direction` so the outbound workflow can be added in v2 without reshaping data.

## Functional Description
Every conversation has a `direction` (inbound | outbound) and a current `stage`. Stage changes are timestamped into a stage-history so the funnel and time-in-stage can be computed. v1 implements the **inbound** stage set and applies `direction = inbound` by default on capture (FR-02/FR-03). The **outbound** stage set is reserved and not surfaced in the v1 UI.

### Inbound stages (v1)
`new → researching → replied → in_conversation → interview → offer → closed`
(closed carries an outcome: `won` | `lost`)

### Outbound stages (v2, reserved)
`drafted → applied → awaiting_reply → in_conversation → interview → offer → closed`

### AI stage classification
During each analysis pass, a **ClassifyStage** use-case runs automatically:
1. **Structural floor**: Reads message directions in the thread to establish a deterministic minimum stage:
   - No reply from the conversation owner → at least `new`
   - Owner has replied once → at least `replied`
   - Back-and-forth exchange → at least `in_conversation`
2. **LLM content read**: Reads the full verbatim thread (in any language) and classifies the content stage among `new | replied | in_conversation | interview | offer`.
3. **Monotonic merge**: The two signals are merged forward-only — AI classification never regresses a stage that a human set manually, and it never closes a conversation (only humans can close, with an outcome). When the LLM provider is unavailable, the structural floor continues to apply.
4. **Backfill**: Existing conversations are classified one-shot by `scripts/backfill_stages.py`.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `conversation_id` | UUID | Yes | FK | Owner |
| `direction` | enum | Yes | inbound \| outbound (default inbound) | Workflow |
| `stage` | enum | Yes | current stage from the set | Funnel position |
| `outcome` | enum | No | won \| lost (required when closed) | Result |

**stage_event** (history)

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `conversation_id` | UUID | Yes | FK | Owner |
| `from_stage` | enum | No | null on creation | Transition source |
| `to_stage` | enum | Yes | — | Transition target |
| `at` | timestamp | Yes | UTC | Funnel / time-in-stage |

## Business Rules
- `direction` is set at creation; captured messages default to `inbound`.
- A conversation has exactly one current `stage`; each change writes a `stage_event`.
- Moving to `closed` requires an `outcome`.
- **Manual stage changes** remain unconstrained (any → any, recorded as `stage_event`). **AI classification** is the monotonic exception: it reads the thread and advances the stage forward based on content and structure, respecting prior human decisions.
- Outbound stages exist in the model but are **not** exposed in the v1 UI.

## Acceptance Criteria
- Given a captured message, when a conversation is created, then `direction = inbound` and `stage = new`.
- Given a move to `interview`, when applied, then a timestamped `stage_event` is written and the funnel (FR-13) reflects it.
- Given a move to `closed`, when no outcome is set, then the system requires one.
- Given a thread with a back-and-forth exchange, when ClassifyStage runs, then the stage advances to at least `in_conversation` (or higher); when it later moves `interview` manually, the AI respects it and does not regress it.
- Given v1, when browsing the UI, then no outbound-only workflow is shown.

## Error Scenarios
- Closing without outcome → blocked with a prompt.
- Unknown stage value → rejected by schema validation.

## Related Documentation
- [[FR-09-conversation-tracker]] — owns the conversation record
- [[FR-13-analytics-metrics]] — consumes stage events for the funnel
- [[architecture-vision]] §4 — outbound is out of v1 scope

<!--
@meta
id: FR-10
domain: tracking
roles: [job-seeker]
tags: [pipeline, stages, funnel, direction, inbound, outbound]
related-services: [tracker]
status: draft
-->
