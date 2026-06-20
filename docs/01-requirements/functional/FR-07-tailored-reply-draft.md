# FR-07: Tailored Reply Draft (Content Spec)

## Overview
- **ID**: FR-07
- **Epic**: E · Drafting
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want a concise, relevant draft reply that follows a fixed content recipe, so that I can send it after a light edit instead of rewriting an over-stuffed AI draft every time.

## Business Context
Generic AI drafts fail in two specific ways: they **restate the job description** back to the recruiter (who wrote it), and they **dump CV detail** the recruiter already saw in the profile that attracted them. Both are noise, and fixing every draft by hand costs as much time as writing from scratch. A **defined content spec** keeps drafts short, relevant, and consistent — minimizing edits.

## Functional Description
Using the profile (FR-01), extraction (FR-05), position relevance notes (FR-06), the recruiter's **name**, the **conversation stage** (FR-10), and the **prior thread** (verbatim messages), the system generates an **editable** reply that follows the content spec below. Tone is selectable; length is bounded.

The draft is **stage-aware**. The prompt branches based on the conversation stage:
- **`new`** (first contact) → acknowledge + 2–3 grounded fit points + ask for key missing role info (e.g., comp range, remote policy)
- **`replied` / `in_conversation`** (ongoing exchange) → reply directly to the recruiter's LATEST message without re-introducing yourself or re-pitching
- **`interview`** → confirm/coordinate the interview (don't re-pitch the fit)
- **`offer`** → respond to the offer (acceptance, negotiation, or respectful decline)

**Hard rule**: the reply must address the recruiter **by their name** and NEVER emit bracketed placeholders like "[Recruiter Name]".

### Default reply content spec
**Include:**
1. A brief acknowledgement of their outreach / the role.
2. **2–3 relevant fit points** — only genuine touch points between the user's *real* experience and the role's key requirements (from FR-06), each stated briefly.
3. Only the **essential clarifying questions** not already answered (e.g., comp range, remote policy, key tech).
4. A clear **next step** / availability.
5. A sign-off.

**Exclude:**
- Restating or summarizing the job description back to them.
- CV info-dump or experience unrelated to *this* role.
- Any experience not present in the profile (no fabrication/exaggeration).
- Filler and flattery.

## Data Requirements

**Inputs to the drafting service:**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `conversation_id` | UUID | Yes | FK | Owner |
| `recruiter_name` | string | Yes | extracted from contact or message signature | Personalization |
| `stage` | enum | Yes | from FR-10 | Branches the prompt |
| `prior_thread` | message[] | Yes | verbatim messages, ordered by sent_at | Context for stage-aware reply |
| `profile_extracts` | object | Yes | user's experience, goals | Grounding |
| `position_details` | object | Yes | seniority, location, compensation, tech stack, etc. | Full role context |
| `extraction` | object | Yes | from FR-05 | Structured role fields |
| `brief` | object | Yes | from FR-06 | Fit analysis |

**Stored draft:**

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `body` | text | Yes | ≤ length target | The draft |
| `tone` | enum | Yes | warm-professional (default) \| formal \| casual | Style |
| `length_target` | integer | Yes | default ~150 words | Brevity bound |
| `included_points` | string[] | Yes | the fit points used | Traceability / review |
| `generated_at` | timestamp | Yes | UTC | Audit |
| `edited_body` | text | No | user edit | Final version |

## Business Rules
- Every included fit point **must** map to profile-backed evidence; if it can't be grounded, it is **omitted** and a gap is flagged (FR-08) — never invented.
- The draft must not contain a restatement of the JD.
- Default length ≤ ~150 words; tone defaults to warm-professional and is user-overridable (regenerates).
- The reply **must** address the recruiter by name (never "[Recruiter Name]" or generic "Hi there").
- The reply branches on stage: `new` includes 2–3 fit points + clarifying questions; `replied`/`in_conversation` reply to the latest message without re-pitching; `interview` confirms/coordinates; `offer` responds to the offer.
- The draft is always editable by the user before any send action (FR-15).

## Acceptance Criteria
- Given profile + extraction + brief, when a draft is generated, then it contains only grounded fit points, no JD restatement, within the length target.
- Given a tone change, when re-requested, then the draft regenerates in that tone keeping the same content spec.
- Given a role with no profile overlap, when drafted, then the reply expresses honest interest + clarifying questions and carries a gap flag — it does not invent matching experience.

## Error Scenarios
- Provider unavailable → fall back provider (FR-14); if none, show extraction + brief so the user can write manually.
- No active profile → block drafting and prompt to upload (FR-01).
- Draft exceeds length target → auto-tighten or warn before showing.

## Related Documentation
- [[FR-01-experience-and-goal-ingest]] — grounding source
- [[FR-06-company-position-research-brief]] — supplies fit points
- [[FR-08-gap-confidence-highlighting]] — flags ungrounded requirements
- [[FR-15-review-send-assist]] — edit + send

<!--
@meta
id: FR-07
domain: drafting
roles: [job-seeker]
tags: [draft, reply, content-spec, grounding, tone]
related-services: [drafting, llm-provider]
status: draft
-->
