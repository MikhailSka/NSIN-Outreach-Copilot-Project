# FR-15: Review & Send-Assist

## Overview
- **ID**: FR-15
- **Epic**: H · System / configuration
- **Status**: Draft
- **Priority**: Could

## User Story
As a job seeker, I want to edit a draft and quickly get it into my own mail/LinkedIn compose, without the app sending on my behalf, so that I keep final control while losing the copy-paste friction.

## Business Context
Trust and safety: the user must approve every outgoing message — auto-send is explicitly out of scope (v1). At the same time, getting the approved text into the channel should be one step, and the act of sending should update the tracker so the pipeline stays current without extra bookkeeping.

## Functional Description
The user edits the draft (FR-07) inline. The system offers **copy to clipboard** and, for email, **open compose** (a pre-filled `mailto:`). When the user marks the reply **sent**, the system appends it to the conversation thread as an **outbound** message (FR-09), clears `needs_response`, and can advance the stage (e.g., `new`/`researching` → `replied`).

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `draft_id` | UUID | Yes | FK → draft | Source text |
| `final_body` | text | Yes | user-approved | What was sent |
| `action` | enum | Yes | copy \| compose \| mark_sent | Assist mode |
| `sent_at` | timestamp | No | UTC, on mark_sent | Thread ordering |

## Business Rules
- **No automatic sending** in v1 — the app never transmits a message itself.
- "Mark as sent" appends an outbound `message` (verbatim `final_body`) to the thread (FR-09), sets `needs_response = false`, and may advance the stage (FR-10).
- Editing the draft does not lose the original generated version (kept for reference).

## Acceptance Criteria
- Given an edited draft, when "copy" is used, then the final text is on the clipboard.
- Given an email conversation, when "open compose" is used, then a mail compose window opens pre-filled with the body.
- Given "mark as sent", when confirmed, then an outbound message is appended, `needs_response` clears, and the stage can advance.

## Error Scenarios
- Clipboard blocked by the browser → show selectable text as a fallback.
- `mailto:` unsupported / no mail client → fall back to copy.
- Mark-sent on an already-sent draft → no duplicate outbound message.

## Related Documentation
- [[FR-07-tailored-reply-draft]] — the draft being sent
- [[FR-09-conversation-tracker]] — appends outbound, clears needs-response
- [[FR-10-pipeline-stages-direction]] — stage advance on send

<!--
@meta
id: FR-15
domain: system
roles: [job-seeker]
tags: [send, review, clipboard, mailto, no-auto-send]
related-services: [web-ui, tracker]
status: draft
-->
