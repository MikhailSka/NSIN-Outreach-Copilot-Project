# FR-13: Analytics & Before/After Metrics

## Overview
- **ID**: FR-13
- **Epic**: G · Analytics (Next.js dashboard)
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want metrics on my pipeline so that I can see what's working and quantify the time the assistant saves me.

## Business Context
Metrics convert a pile of conversations into decisions — which channels and roles actually convert, where opportunities stall — and directly support the course rubric's **before/after** evidence (manual ~90 min vs assisted ~5 min per message; see [[architecture-vision]] §8). This is also the demo's "wow" view.

## Functional Description
The dashboard computes, from stored data only: **volume over time**, the **stage funnel** with drop-off, overall **conversion rate**, **channel mix** (email vs LinkedIn vs other), **response rate** (of conversations where the owner sent an outbound message, how many received a later recruiter reply), and **handling-time saved** (weighted sum of per-action AI work, shown as a before/after daily series) shown as a before/after. A date-range filter scopes all metrics.

## Data Requirements

| Metric | Computed from | Notes |
|--------|---------------|-------|
| Volume over time | `message` / `conversation` timestamps | Bucketed by day/week |
| Stage funnel | `stage_event` (FR-10) | Counts + transition drop-off |
| Conversion rate | conversations reaching `offer`/`won` ÷ total | Headline number |
| Response rate | `(conversations with stage in [replied, in_conversation, interview, offer]) ÷ (conversations with direction=outbound OR stage != new)` | Of those contacted, how many replied |
| Channel mix | `conversation.channel` | Where opportunities come from |
| Time saved (per-day series) | `action_event` log with per-action weights | `Σ (manual_minutes − assisted_minutes)` per action per day |

| Config field | Type | Required | Constraints | Purpose |
|--------------|------|----------|-------------|---------|
| Action baselines | object | Yes | see below | Per-action time credit (AI work only) |

**Action time baselines** (per-action model; only genuine AI work is credited):

| Action | Manual minutes | Assisted minutes | Credit (manual − assisted) |
|--------|----------------|------------------|--------------------------|
| `research` | 18 | 0 | 18 min |
| `draft` | 13 | 0 | 13 min |
| `extract` | 1 | 0 | 1 min (structuralization) |
| `import` | 0 | 0 | 0 (app mechanics only) |
| `relevance-triage` (filter) | 0 | 0 | 0 (app mechanics only) |
| `message-added` | 0 | 0 | 0 (app mechanics only) |
| `note-added` | 0 | 0 | 0 (app mechanics only) |

## Business Rules
- Metrics derive **only** from stored data — no external calls.
- **Time-saved is per-action weighted**: `Σ over action_event log of (manual_minutes − assisted_minutes)` per action. Only genuine AI work is credited (research, draft, extract); app mechanics (import, triage, message/note-added) are credited at zero.
- Time-saved **HONEST BASELINES**: research ≈18 min, draft ≈13 min, extract = 1 min. App mechanics are 0 (they exist only because of the app; crediting them inflates the claim).
- Funnel counts reflect the latest stage of each conversation plus historical transitions.
- **Per-day time-saved series** (`time_saved.by_day`) shows daily bars on the dashboard.

## Acceptance Criteria
- Given conversations across stages, when the funnel renders, then it shows counts per stage and drop-off between them.
- Given mixed channels, when the channel-mix renders, then proportions match the underlying data.
- Given M research actions, N draft actions, and K extract actions, when time-saved renders, then it equals `(18×M + 13×N + 1×K)` minutes with the per-action baselines stated on the chart.
- Given a date range, when applied, then all metrics scope to it (volume, funnel, conversion, response rate, time-saved by day).
- Given a conversation where the owner sent an outbound and the recruiter later replied, when response-rate computes, then it counts as a response (stage in [replied, in_conversation, interview, offer]).

## Error Scenarios
- No data → empty charts with guidance, not errors.
- Divide-by-zero (no conversations) → show 0 / "n/a", never crash.

## Related Documentation
- [[FR-10-pipeline-stages-direction]] — supplies stage events
- [[FR-12-pipeline-dashboard]] — hosts these views
- [[architecture-vision]] §7–8 — success criteria and value

<!--
@meta
id: FR-13
domain: analytics
roles: [job-seeker]
tags: [analytics, funnel, metrics, before-after, charts]
related-services: [web-ui, analytics]
status: draft
-->
