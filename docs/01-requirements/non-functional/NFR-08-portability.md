# NFR-08: Local Installability (Windows)

**Status:** Draft

## Quality Characteristic
**Category:** Portability
**Sub-characteristic:** Installability (with Adaptability)

## Priority
Medium

## Description
The system must install and run locally on the author's target environment — Windows — with a small,
documented set of dependencies and no mandatory external services.

## Rationale
v1 is run on one machine (the author's), and the cost/privacy posture forbids cloud hosting
([[NFR-01-cost]], [[NFR-02-privacy-confidentiality]]). So "runs cleanly on this machine from documented
steps" is the relevant portability goal — not cross-cloud portability, which v1 does not need.

## Measurable Criteria
1. A **fresh clone runs on Windows** with **Python 3.12 + Node/Next.js + a local PostgreSQL**, following
   the documented setup.
2. The **default configuration** requires only **local components** — a local LLM **or** the user's
   existing provider key, plus local Postgres; **Gmail is optional** (paste intake works without it).
3. **No OS-specific feature** blocks running on the target Windows machine.

## Measurement Method
- **Testing approach:** clean-environment setup test on Windows from the README; verify a default-config
  run with only local dependencies and no mail account.
- **Tools:** a fresh virtual environment / clean user profile; setup checklist.
- **Environment:** Windows (target machine).
- **Frequency:** per release; full clean-setup test before the demo.

## Affected Components
- Setup scripts & README
- Runtime (Python pipeline, Next.js dashboard)
- Local PostgreSQL

## Related Documents
- [[NFR-05-usability]] — the ≤ 10-minute first-run target
- [[NFR-01-cost]] / [[NFR-02-privacy-confidentiality]] — why local-only, not cloud
- [[architecture-vision]] §6 — runs on Windows, local-first
