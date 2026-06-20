# NFR-01: No Additional Cost (Reuse Existing Resources)

**Status:** Draft

## Quality Characteristic
**Category:** Constraint (cost) — not an ISO/IEC 25010 quality characteristic; recorded as a hard
project constraint (related to Performance Efficiency → Resource utilization).
**Sub-characteristic:** —

## Priority
Critical

## Description
v1 must introduce **no new recurring cost**. The application, its data, and its database run on the
user's own machine (never cloud-hosted by us), and the LLM runs on a subscription the user **already
pays for** (or a local model). Per-message cost is **near-zero / handleable**, not necessarily literal
zero.

## Rationale
The earlier "0 PLN via a local model by default" framing was wrong on two counts: a local-only model
would degrade speed and research quality (conflicts with [[NFR-03-performance]]), and the author
**already pays** for a capable cloud LLM — so reusing it adds **nothing** while keeping performance.
The constraint that actually matters is therefore *no additional spend and no hosting*, not absolute
zero. Productization may revisit this (see [[roadmap]]).

## Measurable Criteria
1. Deploying and running v1 adds **€0 of new recurring cost**: no cloud-hosting bill, no managed
   database, no new SaaS subscription — app, PostgreSQL, and the Next.js dashboard run locally.
2. LLM usage requires **no new account or spend** beyond the user's pre-existing subscription; the
   default provider is one the user already pays for, or a local model.
3. **No paid** web-research or data APIs are called; company/role research uses **free sources only**.
4. The app introduces **no separate per-message charge**; marginal cost is bounded by the user's
   existing subscription usage.

## Measurement Method
- **Testing approach:** configuration review + one end-to-end run; confirm no billable service is
  provisioned and no paid API key is required by the default config.
- **Tools:** manual config/secret inspection; provider call log.
- **Environment:** the author's local machine, default config.
- **Frequency:** per release / before the course demo.

## Affected Components
- Deployment model (local-only)
- LLM provider adapter ([[FR-14-pluggable-llm-provider]])
- Web-research module ([[FR-06-company-position-research-brief]])

## Related Documents
- [[NFR-02-privacy-confidentiality]] — local, no-hosting posture (cost ↔ privacy)
- [[NFR-03-performance]] — why a capable provider (not local-only) is the default
- [[FR-14-pluggable-llm-provider]] — the mechanism that makes provider/cost choice configurable
- [[architecture-vision]] §6 · [[roadmap]] — future productization may change the cost model
