# FR-02: Email Auto-Capture (Gmail)

## Overview
- **ID**: FR-02
- **Epic**: B · Intake (multi-channel capture)
- **Status**: Draft
- **Priority**: Should

## User Story
As a job seeker, I want recruiter emails pulled in automatically so that I don't have to copy-paste every message to keep my pipeline current.

## Business Context
Email is one of the two dominant outreach channels. Manual copying is exactly the friction that made the user abandon a manual tracker (see [[FR-09-conversation-tracker]]). Auto-capture removes that friction for the email channel.

## Functional Description
The system polls a connected Gmail account and ingests messages received since the last poll as `message` records, ready for classification (FR-04) and extraction (FR-05). Access is read-only. An optional label / folder / sender filter narrows what is pulled.

Two capture flows are exposed (ADR-014):

- **Incremental sync** — pulls only mail after the stored `poll_cursor`. It runs as a **background** task (`POST /intake/sync/start` returns immediately) and reports live progress (`processed` of `found` messages) on a poll endpoint (`GET /intake/sync/progress`), so the UI shows a progress bar whenever there is ≥1 message to process; a blocking variant (`POST /intake/poll`) returns the counts inline for scripts/tests. Progress is held in a process-local in-memory store (single-user/local, ADR-010), mirroring the background model-pull progress.
- **History backfill** — a staged `load → triage → analyze` import of the most-recent *N* threads, chosen by the user (presets + custom). It is **repeatable and depth-configurable**: after the first sync the user can fetch a further *N* older messages on demand, run again to go deeper, etc. The staged load is idempotent (threads already imported are skipped), so each run reaches further back without duplicating what is already tracked.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Message identity |
| `source` | enum | Yes | = `email` | Channel |
| `external_id` | string | Yes | unique per account | Dedupe key |
| `from_address` | string | Yes | email format | Sender / contact match |
| `subject` | string | No | max 998 | Context |
| `body` | text | Yes | verbatim | Extraction + thread storage |
| `received_at` | timestamp | Yes | UTC | Ordering |
| `ingested_at` | timestamp | Yes | UTC, on insert | Audit |
| `poll_cursor` | string | Yes | per account | Resume point |

## Business Rules
- Read-only: the mailbox is never modified (no marking read, no deleting).
- Idempotent: a message already ingested (by `external_id`) is never stored twice.
- Only messages after the stored `poll_cursor` are fetched each cycle.
- Credentials are stored outside source code (see [[FR-14-pluggable-llm-provider]] secret handling and [[NFR-02-privacy-confidentiality]]).

## Acceptance Criteria
- Given a new matching email, when the next poll runs, then it appears as a `message` within the configured interval.
- Given an already-ingested email, when polled again, then it is not duplicated.
- Given an expired/invalid credential, when polling, then the failure is surfaced to the user (not silent).
- Given a sync is running with ≥1 message to process, when the user watches the dashboard, then a progress bar shows how many messages have been processed of the total found, and the request that started it returned without blocking.
- Given the user has already done a first sync, when they choose to fetch more history (a count/preset), then the next *N* older messages are imported; running it again fetches further-back messages without re-importing already-tracked ones.

## Error Scenarios
- OAuth/IMAP auth expired → surface a re-auth prompt; pause polling.
- Provider rate limit → back off and retry next cycle.
- Network unavailable → skip this cycle, retain cursor, retry later.
- Partial fetch → commit what succeeded, do not advance cursor past unfetched messages.

## Related Documentation
- [[FR-03-manual-paste-intake]] — the manual counterpart (covers LinkedIn/other)
- [[FR-04-outreach-pre-filter]] — first step applied to captured messages
- [[FR-11-duplicate-detection]] — attaches captured emails to existing conversations

<!--
@meta
id: FR-02
domain: intake
roles: [job-seeker]
tags: [email, gmail, polling, capture]
related-services: [intake, mail-poller]
status: draft
-->
