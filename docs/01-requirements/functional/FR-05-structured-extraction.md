# FR-05: AI Structured Extraction

## Overview
- **ID**: FR-05
- **Epic**: C · Understanding
- **Status**: Draft
- **Priority**: Must

## User Story
As a job seeker, I want the assistant to read a messy recruiter message and pull out the key facts into editable fields, so that I can scan, track, and act on opportunities without parsing raw text myself.

## Business Context
Input is **unpredictable and unstructured**. Recruiter messages rarely arrive as a clean upload; far more often they come as a **LinkedIn message embedded in an HTML email template**, or pasted text full of links, signatures, and boilerplate — with no fixed format, because every recruiter writes differently. Rigid parsing can't cope. The extraction must therefore be **AI-driven** (an LLM instructed to return the target fields), which is flexible enough to handle whatever shape the message takes, and the result must be **correctable by the user** — because the AI will sometimes miss or misread, and the user knows the truth.

## Functional Description
For a captured message (a trusted paste, or auto-captured mail that passed the relevance gate FR-04), an LLM extracts a structured record of the opportunity. Extraction is the **first stage of the asynchronous background pipeline** (extract → research → draft) that runs *after* capture returns, so it never blocks the capture request; its progress is reflected in the conversation's `analysis_status` ([[ADR-006-ARCH-synchronous-pipeline]]). It extracts whatever is present, stores it, and **highlights what is missing or uncertain** (FR-08). Every extracted field is **editable by the user** and **re-runnable by the AI** (the same background pipeline, triggered on demand); missing fields can be filled by the user now or later as the conversation develops.

Crucially, extraction distinguishes the **recruiter / agency** from the **actual hiring company (client)** — recruiters often write "on behalf of our client", so the company in the signature is not always the employer (this feeds research, FR-06).

## Data Requirements

| Field | Type | Required | Constraints | Purpose |
|-------|------|----------|-------------|---------|
| `hiring_company` | string \| null | No | the real employer / client | Identity, research, dedupe |
| `recruiter_company` | string \| null | No | agency / sender org | Distinguish agency vs client |
| `is_via_agency` | boolean | No | "for our client" detected | Routes research (FR-06) |
| `role_title` | string \| null | No | max 255 | Pipeline / fit |
| `recruiter_name` | string \| null | No | — | Contact (FR-11) |
| `seniority` | enum \| null | No | junior…exec | Fit (FR-08) |
| `employment_type` | enum \| null | No | perm \| contract \| b2b \| other | Fit |
| `location` / `remote` | string/enum \| null | No | — | Fit |
| `compensation` | string \| null | No | verbatim | Comparison |
| `tech_stack` | string[] | No | — | Fit / analytics |
| `key_points` | string[] | No | — | Draft grounding (FR-07) |
| `job_url` | string \| null | No | URL | Research (FR-06) |
| `summary` | string | Yes | ≤ 280 chars | List view |
| `confidence` | object | Yes | per-field 0–1 | Highlighting (FR-08) |
| `edited_by_user` | boolean | Yes | default false | Tracks manual corrections |

## Business Rules
- Extraction is performed by an **LLM prompt**, not fixed parsing — it must tolerate arbitrary HTML/text/link layouts.
- Absent information → `null` / empty; the model must **never fabricate** a value.
- Every field is **user-editable**; a user edit overrides the AI value and sets `edited_by_user = true`.
- Re-running extraction must not overwrite user-edited fields without confirmation.
- When the message indicates hiring "for a client", `is_via_agency = true` and `hiring_company` is the client (FR-06 researches the client).
- Output is schema-validated with one automatic retry; persistent failure flags the message for manual entry.

## Acceptance Criteria
- Given a LinkedIn message inside an HTML email, when extracted, then the key fields are populated from the unstructured content and stored.
- Given missing information, when extracted, then those fields are null and **highlighted** for the user (FR-08), fillable manually.
- Given a user edits an extracted field, when saved, then the edit persists and is preserved on re-extraction.
- Given "recruiting for our client X", when extracted, then `hiring_company = X`, `recruiter_company = sender org`, `is_via_agency = true`.

## Error Scenarios
- Invalid JSON after one retry → mark "extraction needs review", keep raw message, allow full manual entry.
- Provider unavailable → fall back per [[FR-14-pluggable-llm-provider]]; else queue for retry.
- Conflicting company signals (signature vs body) → populate both fields, flag for the user (FR-08).

## Related Documentation
- [[FR-04-outreach-pre-filter]] — gates what reaches extraction
- [[FR-06-company-position-research-brief]] — consumes `hiring_company` / `job_url`
- [[FR-08-gap-confidence-highlighting]] — highlights missing / low-confidence fields
- [[FR-14-pluggable-llm-provider]] — the LLM behind extraction (extraction is a per-action override target)
- [[ADR-006-ARCH-synchronous-pipeline]] — the asynchronous background pipeline whose first stage is extraction
- [[data-architecture]] — these fields are codified as the `extractions` table

<!--
@meta
id: FR-05
domain: understanding
roles: [job-seeker]
tags: [extraction, ai, prompt, unstructured, editable, agency-client]
related-services: [extractor, llm-provider]
status: draft
-->
