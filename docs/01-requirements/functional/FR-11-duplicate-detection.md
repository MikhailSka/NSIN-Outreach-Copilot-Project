# FR-11: Duplicate / Already-Contacted Detection

## Overview
- **ID**: FR-11
- **Epic**: F · Tracking
- **Status**: Draft
- **Priority**: Should

## User Story
As a job seeker, I want to be warned when a new message is from a recruiter or company I've already spoken with, so that I don't duplicate outreach or contradict an earlier conversation.

## Business Context
At high volume the same recruiter or company re-contacts (or a second recruiter pitches the same employer). Without detection, the user opens a fresh thread, loses prior context, and risks an inconsistent reply. Detection keeps one coherent history per relationship and feeds the attach-vs-new decision in [[FR-09-conversation-tracker]].

## Functional Description
When a new message arrives, the system matches it against existing contacts/conversations. A strong key (recruiter **email**) auto-attaches to the existing conversation and surfaces the prior thread. A weaker signal (fuzzy **name + company**) is **suggested** for the user to confirm rather than auto-merged.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `candidate_message_id` | UUID | Yes | FK → message | The new message |
| `matched_conversation_id` | UUID | No | FK | Suggested/!confirmed match |
| `match_basis` | enum | Yes | email \| name_company_fuzzy \| none | How matched |
| `match_score` | decimal(3,2) | Yes | 0–1 | Confidence |
| `resolution` | enum | Yes | auto_attached \| user_confirmed \| new | Outcome |

## Business Rules
- **Email match** (normalized, case-insensitive) → auto-attach to the existing conversation.
- **Name + company fuzzy** match above threshold → suggest "same as X?", require user confirmation.
- No match → open a new conversation.
- The user can always override (split a wrong attach, or merge a missed duplicate).

## Acceptance Criteria
- Given a second email from the same recruiter address, when ingested, then it attaches to the existing conversation and the prior messages are shown.
- Given a different recruiter pitching the same company, when ingested, then the system suggests a link and waits for confirmation.
- Given a genuinely new contact, when ingested, then a new conversation is created.

## Error Scenarios
- Ambiguous match (multiple candidates) → present the options; default to new on no choice.
- Missing email and sparse name → treat as new; allow manual merge later.

## Related Documentation
- [[FR-09-conversation-tracker]] — attach-vs-new target
- [[FR-02-email-auto-capture]] / [[FR-03-manual-paste-intake]] — sources of new messages

<!--
@meta
id: FR-11
domain: tracking
roles: [job-seeker]
tags: [dedupe, matching, contacts, already-contacted]
related-services: [tracker, matcher]
status: draft
-->
