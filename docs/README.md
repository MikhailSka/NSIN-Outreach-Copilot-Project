# Architecture Documentation — Outreach Copilot

TOGAF ADM is used here as a **lightweight skeleton**, deliberately scaled down to a
solo, time-boxed course project (PJATK NSIN — *Narzędzia Sztucznej Inteligencji*,
due **2026-06-20**). We keep the artifacts that add real design value and satisfy the
grading rubric; we drop the enterprise ceremony a one-person project doesn't need.

## What we keep vs. drop

**Kept (adapted, short):**
- Architecture Vision — problem + numbers, goals, scope, constraints *(TOGAF Phase A)*
- Business view — Business Case + Market Research (segments, market gap, positioning) *(Phase B)*; as-is/to-be also summarized in the Vision
- Functional + Non-Functional Requirements *(Requirements Management)*
- Application + Data Architecture, with C4 diagrams + PostgreSQL schema *(Phase C)*
- Technology Architecture — stack (Python pipeline · Next.js dashboard · PostgreSQL) + LLM-provider rationale *(Phase D)*
- Architecture Decision Records — cross-cutting, Nygard format
- Risk register — feeds the rubric's "critical analysis"
- Roadmap / build increments *(Phase E/F, trimmed)*

**Dropped (out of scope for a solo project):**
- Stakeholder management & communications plan
- Architecture governance board, Architecture Contracts, formal Statement of Architecture Work
- Capability-based planning, business-scenario workshops, gap-analysis matrices
- Phase G/H change-management ceremony — replaced by a short "future work" note

## Document map

Four numbered areas; root holds only this map + the course brief.

| Area | Artifact *(TOGAF phase)* | Path | Status |
|---|---|---|---|
| root | Task Brief — rubric decode + self-score checklist | `task-brief.md` | Draft |
| 00 · Vision | Architecture Vision — problem, goals, scope *(A)* | `00-vision/architecture-vision.md` | Draft |
| 00 · Vision | Project Canvas — Lean Canvas + AI strip | `00-vision/project-canvas.md` | Draft |
| 00 · Vision | Business Case — segments, gap, positioning *(B)* | `00-vision/business-case.md` | Draft |
| 00 · Vision | Market Research — competitive landscape + gap *(B)* | `00-vision/market-research.md` | Draft |
| 00 · Vision | Roadmap — product evolution v1 → v2 → vision *(E/F)* | `00-vision/roadmap.md` | Draft |
| 01 · Requirements | Functional Requirements (15 — one file each) | `01-requirements/functional/` | Draft |
| 01 · Requirements | Non-Functional Requirements (8 — one file each) | `01-requirements/non-functional/` | Draft |
| 02 · Architecture | Application Architecture + C4 *(C)* | `02-architecture/application-architecture.md` | Draft |
| 02 · Architecture | Data Architecture + PostgreSQL schema, DBML *(C)* | `02-architecture/data-architecture.md` | Draft |
| 02 · Architecture | Technology Architecture — stack + rationale *(D)* | `02-architecture/technology-architecture.md` | Draft |
| 03 · Governance | Decisions — 11 ADRs, Nygard | `03-governance/decisions/` | Accepted |
| 03 · Governance | Risk register — 14 risks, scored | `03-governance/risk-register.md` | Draft |

## Conventions

- **ADRs**: Nygard format (Context · Decision · Status · Consequences), decision-first ordering.
- **Diagrams**: C4 model (Context / Container / Component) in Mermaid.
- **Requirements**: tabular; every FR/NFR has an ID + acceptance criteria.
- This documentation is **standalone** — no links into the personal knowledge base.

## Rubric mapping (PJATK NSIN, 100 pts)

Full rubric decode, grader signals, submission package, and self-score checklist live in
**`task-brief.md`**. Summary of where each criterion is evidenced:

| Criterion | pts | Where it's evidenced |
|---|---|---|
| Problem identification + justification | 20 | `00-vision/architecture-vision.md` (problem + numbers) |
| AI-tool selection + justification | 10 | `02-architecture/technology-architecture.md` + `03-governance/decisions/ADR-001` |
| Implementation — demo + docs | 40 | code (Next.js + Python + Postgres) + project `README` (maintenance) |
| Critical analysis — risks, limits | 10 | `03-governance/risk-register.md` |
| Presentation + communication | 20 | 5-min deck + live demo |
