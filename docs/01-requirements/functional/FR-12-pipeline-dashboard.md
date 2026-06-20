# FR-12: Pipeline Dashboard

## Overview
- **ID**: FR-12
- **Epic**: G · Analytics (Next.js dashboard)
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want a dashboard that lists all my conversations with search, filters, and a detail view, so that I can run my whole pipeline from one screen.

## Business Context
The Next.js dashboard is the primary surface for reviewing and operating the pipeline. It makes the comprehensive tracker (FR-09) usable and is where the relevance bucket (FR-04), fit/gap flags (FR-08), and the "needs response" queue become actionable. A good UI here is what turns this from a script into something the user actually keeps using.

## Functional Description
A **list view** shows all conversations with search and combinable filters (stage, company, channel, status, **needs-response**, direction, goal-fit), each row summarizing key extracted fields and current stage. A **detail view** shows the full verbatim thread (FR-09), the research brief (FR-06), the draft (FR-07), fit/gap flags (FR-08), and stage history — with inline editing of stage, status, and notes. A separate **"not relevant" bucket** (FR-04) is available for auditing skipped mail.

## Data Requirements
Reads (no new entities): `conversation`, `message`, `contact`, extraction (FR-05), brief (FR-06), draft (FR-07), flags (FR-08), `stage_event` (FR-10).

| View element | Source | Purpose |
|--------------|--------|---------|
| List rows | conversation + extraction summary | Scan pipeline |
| Filters | conversation.{stage, channel, status, needs_response, direction} + goal-fit (FR-08) | Narrow focus |
| Detail thread | message (verbatim) | Full context |
| Detail panels | brief, draft, flags, stage history | Act on the opportunity |
| Not-relevant bucket | FR-04 skipped messages | Audit the filter |

## Business Rules
- Default sort: **needs-response first**, then most-recent activity.
- Filters combine with AND.
- Edits to stage/status/notes from the detail view persist immediately (FR-09) and write a `stage_event` when stage changes (FR-10).
- Large lists are paginated.

## Acceptance Criteria
- Given the "needs response" filter, when applied, then only conversations awaiting my reply are shown.
- Given a conversation opened, when viewed, then the verbatim thread, brief, draft, and flags are visible.
- Given a stage edit in the detail view, when saved, then it persists and the funnel (FR-13) updates.
- Given a company search term, when entered, then matching conversations are listed.

## Error Scenarios
- No data yet → friendly empty state with a prompt to paste a message.
- Data load failure → surfaced error with retry, not a blank screen.
- Very large pipeline → pagination / lazy load keeps the view responsive.

## Related Documentation
- [[FR-09-conversation-tracker]] — data shown and edited
- [[FR-13-analytics-metrics]] — the metrics companion view
- [[FR-04-outreach-pre-filter]] / [[FR-08-gap-confidence-highlighting]] — bucket and flags surfaced here

<!--
@meta
id: FR-12
domain: analytics
roles: [job-seeker]
tags: [dashboard, nextjs, list, detail, filters, ui]
related-services: [web-ui, tracker]
status: draft
-->
