# Risk Register — Outreach Copilot (v1)

*Last reviewed: 2026-05-31 · Owner: project owner (solo) · Next review: before submission (2026-06-20)*

> **Solo-scoring caveat:** scores are the owner's **draft, unconfirmed** estimates (risk storming is
> normally a group exercise — see [[risk-analysis]]). `Impact × Likelihood`, each 1–3.
> **Bands:** 1–2 Low (green) · 3–4 Medium (yellow) · **6–9 High (red)**.
> Direction: `+` improving · `-` worsening · blank stable.

## Register


| ID   | Risk                                                                     | Dimension       | I   | L   | Score | Dir | Strategy → mitigation                                                                                                                                                           | Status     |
| ---- | ------------------------------------------------------------------------ | --------------- | --- | --- | ----- | --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- |
| R-01 | LLM fabricates extracted fields or invents experience in a draft         | Correctness     | 3   | 2   | **6** | +   | **Mitigate** — schema validation + 1 retry; null-not-fabricated; confidence/gap flags; abstain ([[NFR-06-correctness-no-hallucination]], [[FR-08-gap-confidence-highlighting]]) | Mitigating |
| R-02 | Live demo fails on the day (network / API outage)                        | Operational     | 3   | 2   | **6** |     | **Mitigate** — recorded 2–3 min demo video as plan-B; rubric ignores tech failure if plan-B exists ([[NFR-04-reliability]])                                                     | Mitigating |
| R-03 | Full coded v1 not finished by 2026-06-20 (alongside job search + thesis) | Schedule        | 3   | 2   | **6** |     | **Mitigate** — build Must-core only (10 FRs); paste-first; mockup is rubric-acceptable; feature-based + TDD keep scope contained                                                | Mitigating |
| R-04 | LLM provider unavailable / rate-limited                                  | Reliability     | 2   | 2   | 4     |     | **Mitigate** — configured fallback provider; retain data on error ([[NFR-04-reliability]])                                                                                      | Mitigating |
| R-05 | End-to-end exceeds the 5-min target (slow/local model)                   | Performance     | 2   | 2   | 4     |     | **Mitigate** — capable provider as default; async I/O; per-stage budgets ([[NFR-03-performance]], [[ADR-001-INT-llm-provider-and-tooling]])                                     | Mitigating |
| R-06 | Wrong company researched (agency mistaken for the client)                | Correctness     | 2   | 2   | 4     |     | **Mitigate** — extraction detects "for our client"; flag if employer unclear ([[FR-05-structured-extraction]], [[FR-06-company-position-research-brief]])                       | Open       |
| R-07 | Docker setup friction on the demo laptop                                 | Deployment      | 2   | 2   | 4     |     | **Mitigate** — one-command Compose; clean-setup test before demo ([[ADR-008-INFRA-docker-compose-packaging]], [[NFR-08-portability]])                                           | Mitigating |
| R-08 | AI-assisted code ships unverified / buggy                                | Quality         | 2   | 2   | 4     | +   | **Mitigate** — TDD enforced: failing test first, nothing "done" until green ([[ADR-009-DX-test-driven-development]])                                                            | Mitigating |
| R-09 | Web research blocked/empty (robots / 404 / paywall)                      | Reliability     | 1   | 3   | 3     |     | **Mitigate** — graceful degradation; drafting proceeds without a brief ([[FR-06-company-position-research-brief]], [[NFR-04-reliability]])                                      | Mitigating |
| R-10 | Personal data sent to a cloud LLM unintentionally                        | Confidentiality | 3   | 1   | 3     |     | **Mitigate** — local-provider option; explicit warning on cloud; env-var secrets ([[NFR-02-privacy-confidentiality]])                                                           | Mitigating |
| R-11 | Data loss / DB corruption                                                | Data integrity  | 3   | 1   | 3     |     | **Mitigate** — Postgres + Docker volume; errors surfaced, no silent drop ([[FR-09-conversation-tracker]])                                                                       | Mitigating |
| R-12 | LinkedIn has no free/legal API — cannot auto-capture LinkedIn            | Integration     | 1   | 3   | 3     |     | **Accept** — designed around via paste intake ([[FR-03-manual-paste-intake]]); monitor ToS                                                                                      | Accepted   |
| R-13 | Gmail OAuth setup / token expiry breaks auto-capture                     | Integration     | 1   | 2   | 2     |     | **Accept** — paste is the primary path; email is optional; re-auth prompt ([[ADR-007-INT-gmail-api-intake]])                                                                    | Accepted   |
| R-14 | FastAPI learning curve (owner more familiar with Flask)                  | Team capacity   | 1   | 2   | 2     | +   | **Accept** — coding with AI; explicit types; abundant examples ([[ADR-002-ARCH-fastapi-backend-nextjs-frontend]])                                                               | Accepted   |


**Summary:** 3 reds (R-01, R-02, R-03), all with active mitigations; 5 yellows; 6 greens.
No risk is both un-mitigated and un-accepted.

## Sensitivity points

*(one component drives one quality attribute → candidates for a fitness function / metric)*

- **LLM provider + model choice** drives correctness, latency, **and** cost simultaneously ([[ADR-001-INT-llm-provider-and-tooling]]).
- **Relevance-gate threshold (FR-04)** drives the noise-vs-missed-opportunity balance on the auto-capture path.

## Tradeoff points

*(one decision pulls two attributes in opposite directions → live in ADRs)*

- **Local vs cloud LLM** — privacy + zero-cost (local) ↔ performance + quality (cloud). Resolved by making it configurable, default = existing subscription ([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]], [[NFR-03-performance]]).
- **Relevance-gate strictness** — precision (less noise) ↔ recall (never drop a real opportunity). Deliberately biased toward **recall**: borderline → included ([[FR-04-outreach-pre-filter]]).

## Non-risks

*(deliberate, safe-under-current-assumptions — recorded so they aren't re-litigated)*

- **PostgreSQL** and **Docker Compose** — proven, mature; no novelty risk.
- **Feature-based + TDD** — proven approach the owner has chosen deliberately.
- **Paste-first intake** — removes any dependency on a fragile email/LinkedIn API for the core flow.
- **No auth in v1** — safe because single-user and localhost-only ([[ADR-010-SEC-no-auth-v1]]); revisited only if productized.

## Productization (v2+) risks

Market/competition risks (e.g., an incumbent adding inbound handling) are **out of scope for v1** and
already captured in the business analysis — see [[market-research]] §Risks & Caveats.

## Related Documentation

- [[03-governance/decisions/README|ADRs]] — high risks appear as ADR consequences
- [[01-requirements/non-functional/README|NFRs]] — the quality attributes scored here
- [[market-research]] — productization-stage risks

