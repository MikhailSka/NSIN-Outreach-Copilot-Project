# NFR-07: Modularity & Maintainability

**Status:** Draft

## Quality Characteristic
**Category:** Maintainability
**Sub-characteristic:** Modularity (with Modifiability, Analyzability)

## Priority
High

## Description
The system must be easy to extend and to hand over: a new LLM provider drops in behind one interface,
modules can change in isolation, and documentation lets someone else run and maintain it.

## Rationale
Two forces make this load-bearing. First, the cost/privacy posture ([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]])
depends on being able to swap LLM providers freely — that only works if the provider is cleanly
abstracted. Second, the rubric grades **maintenance documentation** directly ("who takes this over, and
how"), and penalizes its absence.

## Measurable Criteria
1. Adding a new LLM provider requires implementing **only the provider interface** — verified by adding a
   stub provider whose diff is **confined to one adapter** (no changes to extraction/research/drafting/UI).
2. **Maintenance documentation** exists and covers: **run**, **add a provider**, **change a prompt**,
   **add/replace the experience document**, and **hand-over** (owner, known limits, troubleshooting).
3. Core modules — **intake / extraction / research / drafting / tracking / dashboard** — are separated so
   each can be modified without touching the others.

## Measurement Method
- **Testing approach:** implement a throwaway/stub provider and confirm the change set is limited to its
  adapter; review the README against the documentation checklist; module-boundary inspection.
- **Tools:** version-control diff; documentation checklist; code review.
- **Environment:** the repository.
- **Frequency:** per release; documentation checked before submission.

## Affected Components
- LLM provider abstraction ([[FR-14-pluggable-llm-provider]])
- Module structure (intake / extraction / research / drafting / tracking / dashboard)
- README / maintenance docs

## Related Documents
- [[FR-14-pluggable-llm-provider]] — the one-interface contract
- [[NFR-01-cost]] / [[NFR-02-privacy-confidentiality]] — why provider-swap must be cheap
- [[task-brief]] — rubric maintenance-docs criterion
