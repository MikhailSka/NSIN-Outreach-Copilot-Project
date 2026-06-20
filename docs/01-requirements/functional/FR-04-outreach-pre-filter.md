# FR-04: Recruiter Relevance Filter (Automatic)

## Overview
- **ID**: FR-04
- **Epic**: C · Understanding
- **Status**: Draft
- **Priority**: Should

## User Story
As a job seeker connecting a real, busy inbox, I want the assistant to automatically tell recruiter/job messages apart from everything else (invoices, marketplace, newsletters), so that only relevant outreach enters my pipeline and the noise is skipped.

## Business Context
A main Gmail account is full of non-recruitment mail — invoices, marketplace notifications, receipts, newsletters — with recruiter messages scattered between them. Running extraction, research, and drafting on all of it is wasteful and clutters the pipeline. This filter is a **hard gate**: it answers one question — *is this recruitment outreach at all?* — and **skips** anything that isn't. (Whether a recruitment message *fits my goals* is a separate, softer judgement handled by [[FR-08-gap-confidence-highlighting]], which never auto-rejects.)

## Functional Description
For each **auto-captured** message ([[FR-02-email-auto-capture]]) the system:
1. Checks whether the message was already seen / classified / processed (idempotency) and skips re-work if so.
2. Uses AI to classify it as **recruitment outreach** vs **other** (invoice, marketplace, newsletter, personal, sales, …).
3. If **other** → marks it *not relevant* and **excludes it from the active pipeline** (no extraction/research/draft). If **recruitment** → passes it to extraction (FR-05).

Skipped messages are retained in a low-priority "not relevant" bucket (so they are never re-analyzed and can be audited if the inbox is noisy), but they are not surfaced as opportunities.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `message_id` | UUID | Yes | FK → message | Subject of classification |
| `is_recruitment` | boolean | Yes | — | Hard gate result |
| `category` | enum | Yes | recruitment \| invoice \| marketplace \| newsletter \| sales \| personal \| other | Why skipped |
| `confidence` | decimal(3,2) | Yes | 0.00–1.00 | Borderline review |
| `processed` | boolean | Yes | default false | Idempotency guard |
| `classified_by` | string | Yes | model/prompt id | Audit / reproducibility |

## Business Rules
- **Scope:** this gate applies to **auto-captured** mail ([[FR-02-email-auto-capture]]); **manually pasted** messages ([[FR-03-manual-paste-intake]]) are trusted and **bypass** it — by pasting, the user vouches for the message, so it proceeds straight to extraction.
- The gate decides **recruitment vs not** — it does **not** judge role fit or seniority (that is FR-08).
- Non-recruitment messages are excluded from the pipeline and the active list, but **retained** (not hard-deleted) so they are not reprocessed and remain auditable.
- A message already marked `processed` is not re-classified.
- Borderline/low-confidence recruitment-likely messages default to **included** (false negatives are worse than a little noise) and are flagged for the user.

## Acceptance Criteria
- Given a **manually pasted** message ([[FR-03-manual-paste-intake]]), when processed, then the relevance gate is **skipped** and it proceeds straight to extraction (FR-05).
- Given an invoice or marketplace email, when classified, then it is categorized non-recruitment and excluded from the pipeline.
- Given a recruiter message, when classified, then it is marked recruitment and passed to extraction.
- Given an already-processed message, when polled again, then it is not re-classified or duplicated.
- Given a borderline message, when confidence is low, then it is included (not skipped) and flagged for review.

## Error Scenarios
- Classifier unavailable → default to **included** + flag "unclassified" (never silently drop a possible opportunity).
- Mass-skip risk (many borderline in one batch) → surface a summary so the user can spot a mis-tuned filter.

## Related Documentation
- [[FR-05-structured-extraction]] — runs only on recruitment messages
- [[FR-08-gap-confidence-highlighting]] — the *soft* fit/goal judgement (never rejects)
- [[FR-02-email-auto-capture]] — the noisy source this gate protects against
- [[FR-12-pipeline-dashboard]] — where the "not relevant" bucket can be audited

<!--
@meta
id: FR-04
domain: understanding
roles: [job-seeker]
tags: [classification, filter, recruitment, inbox-noise, gate]
related-services: [classifier]
status: draft
-->
