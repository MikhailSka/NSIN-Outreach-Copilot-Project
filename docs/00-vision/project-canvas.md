# Project Canvas — Outreach Copilot

**One-page summary · Lean Canvas + AI-project blocks · Status: Draft · 2026-05-31**

> The whole project on one page — the cover sheet / elevator pitch of the dossier. Every block is
> **distilled** from the detailed docs (linked at the bottom); nothing here is new. When the course's
> own Canvas template (`instrukcja_projektu.md`) arrives, we map these blocks onto its exact boxes —
> the content stays, only the labels/layout change.

## Lean Canvas

| **Problem** | **Solution** | **Unique Value Proposition** |
|---|---|---|
| Multi-channel recruiter outreach (email + LinkedIn). Handling **one properly ≈ 90 min** (research + tailored reply). ~10/week → **~15 h/week** → most triaged away → missed/forgotten opportunities, inconsistent replies, **no memory or metrics**. | Five-step local pipeline: **Capture** (email auto + paste) → **Understand** (AI extract) → **Research** (company + role brief) → **Draft** (tailored reply) → **Track** (full thread + stages + analytics). | *"Turn a noisy inbox of recruiter outreach into a researched, drafted, tracked, and measured pipeline — locally, privately, for free."* The **only inbound-first, local, IT-focused** recruiter copilot. |
| **Key Metrics** | **Unfair Advantage** | **Customer Segments** |
| **< 5 min/message** (vs ~90); **€0 added cost**; draft sendable after a light edit; funnel / conversion / channel-mix / **time-saved**; zero duplicate or forgotten outreach. | **No existing tool handles the inbound recruiter conversation** (capture + research + reply + track) — incumbents are cloud-only and outbound. **Local-first + IT-domain grounding** are hard for SaaS rivals to copy. | Primary: **in-demand IT professionals being head-hunted** (passive) + **active IT switchers**. Early adopter: the author. v2+: career-changers / bootcamp grads. |
| **Channels** | **Cost Structure** | **Revenue Streams** |
| v1: personal / local tool. v2 (productization): open-source + IT job-seeker communities. | **No *additional* cost** — runs locally (no hosting), LLM via an **existing subscription** or local model, free web research → **~€0 new**. | v1: none (free, personal). v2 hypothesis: **freemium** (free local core; paid hosted/sync/team), within the sourced **$8–50/mo** band. |

## AI-project strip *(what the course rubric grades)*

| **AI tools** | **Architecture pattern** | **Data** |
|---|---|---|
| **Pluggable LLM** — Claude (subscription) / Gemini (AI Studio) / local Ollama; **Pydantic** schema-validated extraction; **free web research**. *Why these:* zero added cost + privacy + swappable. | **Local AI pipeline:** intake → extract / research / draft → **PostgreSQL** → analytics dashboard. **FastAPI** backend + **Next.js** frontend, hexagonal, **Docker Compose**. | **In:** recruiter messages (email / LinkedIn paste), the user's **CV/profile + goals**, free web sources. **Store:** local PostgreSQL (conversations, messages, AI artifacts, stage history). |

**Top risks → mitigation:** LLM hallucination → schema validation + abstain/flags · live-demo failure → recorded video plan-B · scope vs 2026-06-20 deadline → build Must-core only.

---

*Drawn from:* [[architecture-vision]] (problem, value, metrics) · [[business-case]] (segments, UVP) ·
[[market-research]] (unfair advantage) · [[03-governance/decisions/README|ADRs]] + [[technology-architecture]] (tools, architecture) ·
[[data-architecture]] (data) · [[risk-register]] (risks) · [[roadmap]] (v2 channels/revenue).
