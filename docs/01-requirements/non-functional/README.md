# Non-Functional Requirements — Outreach Copilot (v1)

One file per requirement, ISO/IEC 25010-aligned, with measurable criteria (Bass 6-part quality-attribute
scenarios where there's a discrete event). **Scope = v1**: single-user, local, no *additional* cost.
Need traces to [[architecture-vision]]; product evolution (and where these NFRs change) is in [[roadmap]].

## Index

| ID | Quality attribute (ISO 25010) | Requirement | Priority |
|----|-------------------------------|-------------|----------|
| [[NFR-01-cost\|NFR-01]] | Constraint — Cost | No *additional* cost: reuse existing LLM subscription, no cloud hosting | Critical |
| [[NFR-02-privacy-confidentiality\|NFR-02]] | Security — Confidentiality | Data stays on the user's machine; content only to the user-chosen provider | Critical |
| [[NFR-03-performance\|NFR-03]] | Performance — Time behavior | End-to-end handling **< 5 min** per message | High |
| [[NFR-04-reliability\|NFR-04]] | Reliability — Fault tolerance | Graceful degradation; no data loss; recorded plan-B | High |
| [[NFR-05-usability\|NFR-05]] | Usability — Operability | Low-friction setup and updates (so it isn't abandoned) | High |
| [[NFR-06-correctness-no-hallucination\|NFR-06]] | Functional suitability — Correctness | Schema-valid, no fabrication, abstain-not-hallucinate | Critical |
| [[NFR-07-maintainability\|NFR-07]] | Maintainability — Modularity | One-interface provider swap; hand-over docs | High |
| [[NFR-08-portability\|NFR-08]] | Portability — Installability | Runs on Windows with Python + Node + local Postgres | Medium |

## The cost principle (NFR-01) — read this
v1's constraint is **no *additional* cost**, **not** literal zero. The author already pays for a capable
cloud LLM subscription, so reusing it adds **€0** while keeping performance (a local-only model could
break [[NFR-03-performance]] and may not handle research well). The app itself is **never cloud-hosted** —
it runs on the user's machine. Productization may change this (see [[roadmap]]).

## Deliberately out of v1 scope
Revisit only if productized: horizontal **scalability** / capacity, **availability** / uptime SLAs,
**multi-tenant** security & isolation, **internationalization**, formal **accessibility** compliance.
A single-user local tool does not need them, and pretending it does would be requirements theatre.
