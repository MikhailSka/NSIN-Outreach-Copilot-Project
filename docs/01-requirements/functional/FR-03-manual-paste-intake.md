# FR-03: Manual Paste Intake

## Overview
- **ID**: FR-03
- **Epic**: B · Intake (multi-channel capture)
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want to paste a LinkedIn (or any) message and process it on demand so that I can handle the channels that have no usable API.

## Business Context
LinkedIn — the second dominant channel — has no free/legal API, so the message body must be pasted. Paste also covers any other channel (job-board mail, referral, DM). This is the **always-available** intake path and the backbone of the demo.

## Functional Description
The user pastes raw message text and optionally tags the source, the sender name, and a job link. The system persists the conversation and the verbatim `message` **immediately** and returns at once; the analysis pipeline (extract → research → draft) then runs **asynchronously in the background**, with the conversation's `analysis_status` reflecting progress (`analyzing` → `ready`/`failed`) so the capture UI never blocks on the slow AI calls ([[ADR-006-ARCH-synchronous-pipeline]]). A manual paste is **trusted**, so it skips the FR-04 relevance gate. The job link, if provided, is passed to research (FR-06).

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Message identity |
| `source` | enum | Yes | linkedin \| email \| other (default linkedin) | Channel |
| `body` | text | Yes | non-empty after trim | The message to process |
| `sender_name` | string | No | max 255 | Contact match (FR-11) |
| `job_url` | string | No | URL format | Passed to research (FR-06) |
| `pasted_at` | timestamp | Yes | UTC, on insert | Ordering / audit |

## Business Rules
- `body` is required; whitespace-only input is rejected.
- `source` defaults to `linkedin` and is user-overridable.
- A pasted message enters the same pipeline as an auto-captured one (single internal `message` shape); a paste skips the FR-04 gate (trusted) whereas auto-capture must pass it.
- Capture is **non-blocking**: the conversation + verbatim message are persisted and returned before the pipeline runs; the pipeline's outcome is surfaced via `analysis_status`, not the capture response ([[ADR-006-ARCH-synchronous-pipeline]]).

## Acceptance Criteria
- Given pasted text, when submitted, then the conversation + verbatim `message` are created and the response returns **immediately** (the extract → research → draft pipeline runs in the background and the conversation shows an `analyzing` status until it completes).
- Given an empty/whitespace paste, when submitted, then it is rejected with a clear message.
- Given a pasted `job_url`, when research runs, then that link is fetched and analyzed (FR-06).

## Error Scenarios
- Empty/whitespace → reject, no record created.
- Body over the length cap → warn and allow truncation, or reject, with the limit stated.
- Malformed `job_url` → accept the message, skip link-fetch, flag "invalid job link".

## Related Documentation
- [[FR-02-email-auto-capture]] — the automated counterpart
- [[FR-06-company-position-research-brief]] — consumes `job_url`
- [[FR-05-structured-extraction]] — next step on the pasted body
- [[ADR-006-ARCH-synchronous-pipeline]] — the asynchronous background pipeline + `analysis_status` that capture triggers

<!--
@meta
id: FR-03
domain: intake
roles: [job-seeker]
tags: [paste, linkedin, capture, manual]
related-services: [intake]
status: draft
-->
