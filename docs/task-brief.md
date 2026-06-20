# Project Task Brief — PJATK NSIN Final Project

**Course:** Narzędzia Sztucznej Inteligencji (AI Tools) · PJATK 2025/26 · Zarządzanie Informacją
**Deadline:** Saturday, **2026-06-20**
**Team:** solo (individual = same requirements as a team)

This document decodes the grading rules (`zasady_zaliczenia_projekt`) into a concrete,
tickable definition of done for the *Outreach Copilot* project. It is the **course-facing**
artifact — separate from the TOGAF architecture documents, which are the engineering-facing ones.

---

## 1. Ground rules

- No-code is permitted and can score 100/100. We **deliberately choose a coded build**
  (Python + Next.js + PostgreSQL) for control and as a portfolio piece — a coded demo is
  equally accepted by the rubric.
- All tools must be **free**; target per-message cost **0 PLN** — met via a free tier / local model; the default reuses an existing subscription at **no added cost** (see [[01-requirements/non-functional/README|NFR-01]]).
- A **recorded demo video** (2–3 min) is the mandatory plan-B. Per the rubric, a technical
  failure during the live demo does **not** lower the grade if a working recording exists.

## 2. Required deliverables → our artifacts

| # | Course deliverable | Our artifact |
|---|---|---|
| 1 | Problem description **with numbers** (~½ A4) | `00-vision/architecture-vision.md` §1 |
| 2 | Filled **Project Canvas** | `00-vision/project-canvas.md` *(Lean Canvas drafted; remap to the course template when available)* |
| 3 | Working **demo or mockup** | coded app (Next.js + Python + Postgres) + recorded video |
| 4 | **Risk table** | `03-governance/risk-register.md` |
| 5 | **Maintenance documentation** | project `README.md` (run / extend / hand-over) |
| 6 | **5-min presentation + Q&A** | slide deck + live demo |

## 3. Scoring rubric (100 pts) → where we earn it

| Criterion | Pts | Earned in |
|---|---|---|
| Problem identification + justification | 20 | Vision (numbers, business case) |
| AI-tool selection + justification | 10 | Technology Architecture + `ADR-001` (why these tools, not the alternatives) |
| Implementation — demo + documentation | 40 | working app + maintenance README |
| Critical analysis — risks, limitations | 10 | risk register + reflection |
| Presentation + communication | 20 | deck + live demo + Q&A |

**Grade scale:** 5.0 = 91–100 · 4.5 = 81–90 · 4.0 = 71–80 · 3.5 = 61–70 · 3.0 = 51–60 · 2.0 < 50.

**Implementation 40 detail (from the rubric slide):** live demo 0–10 · technical quality 0–15 ·
maintenance docs 0–5. The slide details only 30 of the 40 pts; the remaining ~10 most likely
covers realistic test data / structured-output quality — confirm against the model project.

## 4. Grader's "5.0 vs 3.0" signals — our guardrails

**Do:**
- State the problem with **concrete numbers** (time / PLN / frequency).
- Demo with **realistic data**, never an empty workflow.
- **Justify the tool choice** — *why this tool, not the 3 alternatives* (ADR).
- Ship real **maintenance / hand-over docs** ("who takes this over, and how").
- Show an **out-of-scope question → assistant refuses instead of hallucinating**.
- Show a **before/after** comparison (our analytics dashboard covers this directly).

**Avoid (point-costing mistakes):**
- Vague problem ("a lot of time") = 0 pts; quantified ("120 min/day = 800 PLN/mo") = 5 pts.
- Demo on placeholder data.
- Missing risk table or missing maintenance docs.
- (Team only) one person presents while the rest are silent — N/A solo.

## 5. Submission package

Email subject **`[NSI2025] Projekt - Outreach Copilot`**, containing:
- Link to the slides (Gamma / Slides / PPT)
- Link to the demo **or** a recording (≤ 5 min)
- A4 description: problem + tools + reflection
- Filled Project Canvas (screenshots / tables)

## 6. Self-score checklist

- [ ] Problem stated with numbers
- [ ] Tool choice justified against alternatives (ADR-001)
- [ ] Working demo on realistic data
- [ ] Maintenance README (run / extend / hand-over)
- [ ] Risk table with mitigations
- [ ] Out-of-scope refusal demonstrated
- [ ] Before/after analytics shown on the dashboard
- [ ] Canvas filled
- [ ] 5-min deck + recorded plan-B video
- [ ] Submission email assembled
