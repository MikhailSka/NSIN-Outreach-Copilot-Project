# FR-09: Conversation Tracker (Comprehensive)

## Overview
- **ID**: FR-09
- **Epic**: F · Tracking
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker drowning in recruiter messages, I want one place that stores the **full conversation** and tells me **what I still owe a reply to**, so that I stop losing track and stop abandoning a manual file.

## Business Context
Today the user maintains a ~90-entry Markdown file (peers use Excel) and **gave up updating it** because the inflow is too high and every update is manual. The product only earns its keep if it (a) stores the complete thread so nothing is re-typed, (b) makes "what needs answering" obvious, and (c) keeps updates near-zero-effort (auto-append on capture; one-click status). This is the heart of the application — it must be designed comprehensively.

## Functional Description
Each opportunity is a **Conversation** that aggregates: contact + company + role metadata, channel, **direction** (FR-10), status and stage, a **`needs_response`** indicator (received vs owed), free-text notes, the analysis artifacts (extraction FR-05, brief FR-06, draft FR-07), and the **full message thread** — every inbound and outbound message stored **verbatim** and timestamped. New inbound messages auto-append to the matching conversation (FR-11); replies the user sends are appended on "mark sent" (FR-15). Review is comfortable; keeping it current is low-effort.

## Data Requirements

**conversation**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `contact_id` | UUID | Yes | FK → contact | Who |
| `hiring_company` | string | No | max 255 | Grouping / dedupe |
| `role_title` | string | No | max 255 | What |
| `channel` | enum | Yes | email \| linkedin \| other | Source |
| `direction` | enum | Yes | inbound \| outbound | Workflow (FR-10) |
| `status` | enum | Yes | open \| snoozed \| closed | Lifecycle |
| `stage` | enum | Yes | see FR-10 | Funnel |
| `needs_response` | boolean | Yes | derived, default false | "What I owe" queue |
| `next_action` | string | No | free text | Reminder |
| `notes` | text | No | **legacy only (unused)** | — |
| `created_at` / `updated_at` | timestamp | Yes | UTC | Audit |

**conversation_notes** (new table, replaces single `notes` field)

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `conversation_id` | UUID | Yes | FK, cascade on delete | Owner |
| `body` | text | Yes | user-entered text | Note content |
| `tags` | string[] (JSON) | No | preset: "Good fit", "Gap", "Question", "Follow-up", "Important", or custom | Categorization |
| `created_at` | timestamp | Yes | UTC | Ordering |

**message** (thread)

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `conversation_id` | UUID | Yes | FK | Thread owner |
| `direction` | enum | Yes | inbound \| outbound | Who spoke |
| `channel` | enum | Yes | email \| linkedin \| other | Source |
| `body` | text | Yes | **verbatim** | Full content, no loss; long URLs wrap without horizontal overflow |
| `sent_at` | timestamp | Yes | UTC | Ordering (oldest-first in DB) |
| `source` | enum | Yes | email \| paste \| import \| manual | Provenance |

**Thread rendering**: Messages are stored `ORDER BY sent_at ASC` (oldest first) but the UI renders them **newest-first** for natural reading flow.

**contact**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `name` | string | No | — | Display / match |
| `recruiter_company` | string | No | — | Agency/employer |
| `email` | string | No | unique when present | Strong match key (FR-11) |
| `linkedin_url` | string | No | — | Reference |

## Business Rules
- A new inbound message **attaches** to an existing conversation when contact/company matches (FR-11); otherwise it opens a new one.
- Message bodies are stored **verbatim** — never summarized-away (the summary lives on the extraction, not the message).
- **Notes are multi-note**: users keep MULTIPLE notes per conversation, each with optional tags. The legacy `conversation.notes` column remains but is unused; existing single notes were migrated into one `conversation_notes` row each.
- `needs_response` is **true** when the latest message is inbound with no later outbound; set false when the user marks a reply sent (FR-15).
- Updating status / stage / notes is low-effort (auto-append on message capture, one-click status change); no field requires re-typing message content.
- Extraction, brief, and draft are linked to the conversation by `conversation_id`.

## Acceptance Criteria
- Given an inbound message and the user's reply, when stored, then both appear verbatim in the conversation thread in order.
- Given several conversations, when I open the "needs response" view, then only those awaiting my reply are listed.
- Given a status or note edit, when saved, then it persists immediately and updates `updated_at`.
- Given a new inbound on an existing thread, when ingested, then it appends to that thread (not a new one) and sets `needs_response = true`.

## Error Scenarios
- Database unavailable → operation surfaced as failed; no silent data loss; retry offered.
- Duplicate inbound (same `external_id`) → not double-stored.
- Conversation/contact match ambiguous → defer to FR-11 (ask the user), default to a new conversation.

## Related Documentation
- [[FR-10-pipeline-stages-direction]] — stage + direction model
- [[FR-11-duplicate-detection]] — attach-vs-new logic
- [[FR-12-pipeline-dashboard]] — review/operate UI
- [[FR-15-review-send-assist]] — appends outbound, clears needs-response
- [[roadmap]] — bulk import of existing trackers is a v2 item

<!--
@meta
id: FR-09
domain: tracking
roles: [job-seeker]
tags: [tracker, conversation, thread, needs-response, postgres]
related-services: [tracker, db]
status: draft
-->
