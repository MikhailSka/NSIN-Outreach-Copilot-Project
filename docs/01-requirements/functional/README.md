# Functional Requirements — Outreach Copilot

One file per requirement, Wiegers / IEEE 830 style. Priority is MoSCoW (Must / Should / Could).
Need traces to [[architecture-vision]]; quality attributes live in [[01-requirements/non-functional/README|the NFRs]];
product evolution (incl. deferred features) lives in [[roadmap]].

**Scope reminder (v1):** single-user, local-first, free. Workflow direction = **inbound**
("contacted by someone"); the **outbound** ("we apply / we reach out first") workflow is modeled
in the data but reserved for v2 (see [[FR-10-pipeline-stages-direction]]).

## Index

| ID | Requirement | Epic | Priority |
|----|-------------|------|----------|
| [[FR-01-experience-and-goal-ingest\|FR-01]] | Experience & goal ingest | A · Profile | Must |
| [[FR-02-email-auto-capture\|FR-02]] | Email auto-capture (Gmail) | B · Intake | Should |
| [[FR-03-manual-paste-intake\|FR-03]] | Manual paste intake | B · Intake | Must |
| [[FR-04-outreach-pre-filter\|FR-04]] | Recruiter relevance filter (automatic) | C · Understanding | Should |
| [[FR-05-structured-extraction\|FR-05]] | AI structured extraction | C · Understanding | Must |
| [[FR-06-company-position-research-brief\|FR-06]] | Company + position research brief | D · Research | Must |
| [[FR-07-tailored-reply-draft\|FR-07]] | Tailored reply draft (content spec) | E · Drafting | Must |
| [[FR-08-gap-confidence-highlighting\|FR-08]] | Fit, gap & confidence highlighting | E · Drafting | Should |
| [[FR-09-conversation-tracker\|FR-09]] | Conversation tracker (comprehensive) | F · Tracking | Must |
| [[FR-10-pipeline-stages-direction\|FR-10]] | Pipeline stages + direction | F · Tracking | Must |
| [[FR-11-duplicate-detection\|FR-11]] | Duplicate / already-contacted detection | F · Tracking | Should |
| [[FR-12-pipeline-dashboard\|FR-12]] | Pipeline dashboard | G · Analytics | Must |
| [[FR-13-analytics-metrics\|FR-13]] | Analytics & before/after metrics | G · Analytics | Must |
| [[FR-14-pluggable-llm-provider\|FR-14]] | Pluggable LLM provider | H · System | Must |
| [[FR-15-review-send-assist\|FR-15]] | Review & send-assist | H · System | Could |

**Core (Must):** FR-01, 03, 05, 06, 07, 09, 10, 12, 13, 14 — the minimum demoable end-to-end system.
**Extensions (Should/Could):** FR-02, 04, 08, 11, 15.

**Deferred to v2 (see [[roadmap]]):** bulk / AI-assisted import of existing trackers; call-transcript
ingestion; interview-prep and CV guidance. These are intentionally **out of the v1 functional set**.

## The two filters (don't confuse them)
- **FR-04 — hard gate:** *is this recruitment at all?* Non-recruitment mail (invoices, marketplace,
  newsletters) is skipped automatically.
- **FR-08 — soft advice:** *given it is recruitment, does it fit my goals/profile?* Flags fit, gaps,
  and uncertainty but **never rejects** — strategic exceptions are always the user's call.
