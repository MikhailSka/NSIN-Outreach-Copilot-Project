# FR-01: Experience & Goal Ingest

## Overview
- **ID**: FR-01
- **Epic**: A · Profile & setup
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want to give the assistant both my **experience** and my **current goals**, so that it can ground replies in my real background *and* judge how well each opportunity fits what I actually want.

## Business Context
Two different things ground the pipeline. **Experience** (CV / background) is the factual basis for drafting (FR-07) and gap analysis (FR-08). **Goals** (what I'm aiming for right now — e.g., target role = Solution Architect) drive fit judgement (FR-08): a role below my target is *less* likely to interest me, but never auto-rejected, because a strong company can justify a strategic exception (e.g., taking a Solution Engineer seat at Google as a path toward Solution Architect). Without stored goals, the assistant can't tell a great-fit role from a tangential one.

## Functional Description
The user provides:
1. An **experience document** (CV / background) — PDF, DOCX, or Markdown — text-extracted and stored as the "about me" grounding.
2. A short **goals profile** — target role(s), what they're looking for, roles/types to deprioritize, priorities (comp, remote, growth), and whether strategic exceptions are acceptable.

Both are reusable context. Goals are editable at any time (they change over a search).

## Data Requirements

**profile (experience)**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `id` | UUID | Yes | PK | Identity |
| `filename` | string | Yes | max 255 | Display / audit |
| `format` | enum | Yes | pdf \| docx \| md | Parser selection |
| `raw_text` | text | Yes | non-empty after parse | Grounding context |
| `is_active` | boolean | Yes | exactly one active | Current profile |
| `parsed_at` | timestamp | Yes | UTC | Audit |

**goals**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `target_roles` | string[] | Yes | ≥1 | Primary fit signal (FR-08) |
| `avoid_roles` | string[] | No | — | Deprioritize, not reject |
| `priorities` | string[] | No | e.g., remote, comp, growth | Weighting / draft emphasis |
| `deal_breakers` | string[] | No | — | Hard preferences |
| `allow_strategic_exceptions` | boolean | Yes | default true | Keep below-target roles reviewable |
| `notes` | text | No | free text | Context the AI can't infer |
| `updated_at` | timestamp | Yes | UTC | Goals evolve over a search |

## Business Rules
- Exactly **one active experience profile**; a new upload deactivates the previous one.
- The experience profile is the **only** source of personal experience facts — nothing outside it may be asserted as the user's experience (FR-07 / FR-08).
- Goals are **advisory** inputs to fit scoring (FR-08); they never cause a recruiter message to be auto-rejected.
- Goals are independently editable without re-uploading the CV.

## Acceptance Criteria
- Given a valid CV file, when uploaded, then text is extracted, stored, and marked active.
- Given a goals profile with a target role, when saved, then it is available to fit assessment (FR-08) and drafting (FR-07).
- Given updated goals, when saved, then later opportunities are assessed against the new goals.

## Error Scenarios
- Unsupported CV format → reject with accepted formats listed.
- Scanned/garbled CV (empty parsed text) → warn, ask for a text-based file; do not store empty.
- Empty goals (no target role) → allow, but warn that fit assessment will be weaker.

## Related Documentation
- [[FR-07-tailored-reply-draft]] — grounded in experience; positioned by goals
- [[FR-08-gap-confidence-highlighting]] — scores fit against goals + profile
- [[architecture-vision]] §2 — grounding in the experience doc

<!--
@meta
id: FR-01
domain: profile
roles: [job-seeker]
tags: [cv, profile, goals, target-role, grounding, fit]
related-services: [ingest, drafting, fit]
status: draft
-->
