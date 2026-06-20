# FR-06: Company + Position Research Brief

## Overview
- **ID**: FR-06
- **Epic**: D · Research
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want an automatic brief on the **real hiring company** and the **specific role** they sent, so that I can judge fit in seconds instead of researching each opportunity by hand for an hour.

## Business Context
Manual research is the single biggest time cost (~1–2 h per message, [[architecture-vision]] §1). Recruiters almost always reference a company and often a position description or job link — so the brief must cover both the company *and* the role, with role-specific relevance. Two complications must be handled: (1) the named company is sometimes an **agency recruiting for a client**, in which case the *client* is what matters; (2) the brief must run **automatically** once a company/client is known, with no extra user step.

## Functional Description
Once extraction (FR-05) yields a **hiring company** (or client) — and optionally a `job_url` / job description — the system **automatically** produces a two-part brief from **free** web sources:

1. **Company part** — what the (real hiring) company does, rough size, recent notable news.
2. **Position part** — if a job link or description is present, **fetch and parse it**, summarize the role's key requirements and responsibilities, and map them to the user's profile + goals (FR-01) as **relevance notes**.

Every claim cites its source. Research never blocks drafting: on failure, drafting proceeds with whatever exists.

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `conversation_id` | UUID | Yes | FK | Owner |
| `researched_company` | string | Yes | the **real** employer (client if via agency) | What was researched |
| `company_summary` | text | No | ≤ 8 lines | What they do |
| `company_size` | string | No | — | Context |
| `news` | string[] | No | dated items | Talking points |
| `sources` | object[] | Yes | `{title, url}` | Citation / trust |
| `position_source_url` | string | No | URL | The fetched JD link |
| `position_requirements` | string[] | No | from the JD | Fit mapping |
| `position_responsibilities` | string[] | No | from the JD | Role understanding |
| `relevance_notes` | text | No | profile/goal ↔ role mapping | Drives draft fit points |
| `fit_flags` | string[] | No | gaps / mismatches | Feeds [[FR-08-gap-confidence-highlighting]] |
| `generated_at` | timestamp | Yes | UTC | Audit |

## Business Rules
- Research **runs automatically** as soon as a hiring company (or client) is known; no manual trigger required.
- If extraction set `is_via_agency = true`, the **client** is researched, not the recruiter's agency.
- If a `job_url` / job description is present, it **must** be fetched and reflected in the Position part.
- Every web claim carries a source; uncited claims are omitted.
- Free sources only — no paid web-research APIs ([[NFR-01-cost]]); respect site access rules.
- `relevance_notes` map requirements to **profile-backed** evidence only; unmatched ones become gap flags (FR-08), never invented strengths.

## Acceptance Criteria
- Given an extracted hiring company, when extraction completes, then research runs automatically and a brief is attached to the conversation.
- Given "recruiting for our client X", when research runs, then the brief is about **X** (the client), not the recruiter's agency.
- Given a job link, when research runs, then the brief includes role requirements pulled from that link plus relevance notes vs profile and goals.
- Given an unreachable job link, when research runs, then a company brief is produced with a "position link unreachable" note and drafting still proceeds.

## Error Scenarios
- Agency named but client not identifiable → research the agency, flag "client not identified, confirm employer".
- Job URL 404 / blocked / paywalled → note it, continue with the company part.
- Web search returns nothing → minimal brief from the message itself; flag "limited research".
- Source fetch times out → skip that source; never hang the pipeline.

## Related Documentation
- [[FR-05-structured-extraction]] — supplies `hiring_company`, `is_via_agency`, `job_url`
- [[FR-07-tailored-reply-draft]] — consumes relevance notes as fit points
- [[FR-08-gap-confidence-highlighting]] — consumes `fit_flags`

<!--
@meta
id: FR-06
domain: research
roles: [job-seeker]
tags: [research, company, client, agency, job-description, web, fit]
related-services: [research, web-fetch, llm-provider]
status: draft
-->
