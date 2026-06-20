# FR-08: Fit, Gap & Confidence Highlighting (Highlight, Never Reject)

## Overview
- **ID**: FR-08
- **Epic**: E · Drafting
- **Status**: Draft
- **Priority**: Should

## User Story
As a job seeker, I want the assistant to highlight how well a (genuine) recruiter message fits my goals and profile — and where data is uncertain — so that I can decide quickly, while it never silently rejects anything for me.

## Business Context
Once FR-04 has confirmed a message *is* recruitment, the remaining question is *should I engage?* That is a judgement only the user can finalize, for two reasons: (1) a CV does **not** capture a person's whole life, so a "gap" may just be experience the AI doesn't know about; (2) a role **below my target** (e.g., Solution Engineer when my goal is Solution Architect) is usually less interesting but can still be a strategic move at a strong company (the Google example). So this requirement **surfaces** fit, gaps, and uncertainty as advice — it is the deliberate "highlight, never reject" counterpart to FR-04's hard gate.

## Functional Description
Across extraction (FR-05), research (FR-06), and drafting (FR-07), the system **automatically computes** advisory flags:

- **Goal fit** — how the role compares to the user's goals (FR-01): on-target, below-target (possible strategic exception), or off-target; with a short reason.
- **Profile gap** — role requirements with no matching profile evidence ("possible gap — add context if you have it").
- **Low confidence** — extracted fields the AI was unsure about.
- **Ambiguity** — conflicting signals (e.g., agency vs client company).

Flags continue to drive the **dashboard goal-fit breakdown** and the **per-conversation fit dot** (visual indicator). The **goal-fit verdict** is now surfaced as a small **READ-ONLY chip** on the conversation's Notes panel. Users no longer add/dismiss/annotate flags through a "Fit & flags" panel; **note-taking** has moved to FR-09 (the multi-note panel with tagging). No flag hides, rejects, or removes a conversation.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Flag identity |
| `conversation_id` | UUID | Yes | FK | Owner |
| `type` | enum | Yes | goal_fit \| profile_gap \| low_confidence \| ambiguous | Category |
| `verdict` | enum | No | on_target \| below_target \| off_target (goal_fit only) | Quick read |
| `target` | string | Yes | field / requirement / role | What it refers to |
| `message` | string | Yes | human-readable | What to consider |
| `severity` | enum | Yes | info \| warn | Display weight |
| `user_note` | text | No | user context | Augments the draft |
| `dismissed` | boolean | Yes | default false | User control |

## Business Rules
- Flags are **advisory** and **computed automatically**: nothing is filtered, hidden, or rejected on their basis.
- Flags are **read-only** in the UI: the goal-fit verdict appears as a chip; users cannot manually dismiss or annotate flags.
- User context and notes are collected via the FR-09 multi-note panel (not a "Fit & flags" panel). Notes are tagged and may be incorporated into drafting (FR-07).
- `goal_fit` uses the goals from FR-01; a below/off-target verdict **deprioritizes** but never rejects (strategic exceptions are always allowed).
- A `profile_gap` invites the user to add context in their notes; if added, drafting (FR-07) may incorporate it.
- Failure to compute flags must not block extraction, research, or drafting.

## Acceptance Criteria
- Given goals target = Solution Architect and a Solution Engineer role, when assessed, then a `goal_fit = below_target` flag with a reason is shown and the conversation is still fully processed.
- Given a role requirement absent from the profile, when assessed, then a `profile_gap` flag is shown; the conversation still gets research + a draft.
- Given a low-confidence compensation field, when extracted, then it is flagged, not dropped.
- Given a user note on a gap, when drafting re-runs, then the note can be incorporated.

## Error Scenarios
- Flag computation fails → processing completes without flags; log it.
- No goals set → skip `goal_fit`, still compute gaps/confidence; suggest adding goals (FR-01).
- Conflicting flags → show both; do not auto-resolve.

## Related Documentation
- [[FR-04-outreach-pre-filter]] — the *hard* recruitment gate; this FR is the *soft* fit judgement
- [[FR-01-experience-and-goal-ingest]] — source of goals + profile
- [[FR-05-structured-extraction]] / [[FR-06-company-position-research-brief]] — sources of confidence and fit signals
- [[FR-07-tailored-reply-draft]] — consumes user notes and goal-fit verdict
- [[FR-09-conversation-tracker]] — the multi-note panel where users add context and tags

<!--
@meta
id: FR-08
domain: drafting
roles: [job-seeker]
tags: [fit, goals, gaps, confidence, advisory, highlight]
related-services: [drafting, extractor, fit]
status: draft
-->
