# Business Case — Outreach Copilot

**TOGAF Phase B (lean) · Status: Draft · 2026-05-31**

> The business argument behind the project: who has the problem, how big it is, why no existing tool
> solves it, and how we position. Evidence lives in [[market-research]]; the problem economics come
> from [[architecture-vision]]; the staged plan is in [[roadmap]].

## 1. The problem in business terms

A professional being head-hunted or actively searching receives a steady, multi-channel stream of
recruiter outreach (email + LinkedIn dominate). Handling **one** message properly — research the
company/role, judge fit, write a tailored reply, remember the thread — costs **~90 minutes**
(research-dominated). At ~10 messages/week that is **~15 h/week**, which is infeasible alongside a
job. The business consequences are concrete: **lost opportunities** (good messages triaged away),
**inconsistent quality** (rushed replies), and **no memory or metrics** (duplicate/forgotten
outreach, no idea what converts). The cost is real time and real foregone offers — see
[[architecture-vision]] §1 for the worked numbers.

## 2. Who has this problem (target segments)

| Segment | Description | Pain intensity | v1 fit |
|---------|-------------|----------------|--------|
| **S1 — In-demand IT seniors (passive candidates)** | Get frequent unsolicited recruiter inbound while employed | High — pure triage overload | **Primary** |
| **S2 — Active IT switchers** | Running a structured search across channels | High — pipeline chaos | **Primary** |
| **S3 — Career-changers / bootcamp grads** | Need structure + prep, lower inbound volume | Medium | v2/v3 |

**Primary user profile (S1/S2):** mid–senior IT professionals; time-poor; tool-comfortable;
privacy-conscious; already juggling 3–5 disconnected apps (inbox, LinkedIn, a notes/Excel tracker,
a résumé tool). IT-first is deliberate — it is the domain where we can judge genuine role fit and
technical relevance, which is the hard part of a good reply.

## 3. The market gap

The competitive scan ([[market-research]], 20 products) is unambiguous: the market is **saturated on
the outbound side** (application trackers, auto-apply bots, résumé/cover-letter optimizers) and has a
**separate silo of interview-prep tools** — but:

- **No product handles the inbound recruiter conversation** (capture the message → research the
  company → draft a grounded reply → track the verbatim thread). The two decisive capabilities —
  *inbound capture* and *AI reply-to-recruiter* — are absent across **every** tool reviewed.
- **No product combines** outreach-handling + research + reply + tracking + interview-prep +
  CV-tailoring. Even self-described "all-in-one" suites are outbound + prep only.
- **Every incumbent is cloud-only and paid.** Local-first/private and free is unoccupied.

That intersection — **inbound-first + local/private + IT-focused** — is the white space.

## 4. Positioning & value proposition

> **Outreach Copilot is the inbound-first, private, IT-focused copilot for managing recruiter
> conversations** — it turns a noisy inbox of recruiter outreach into a researched, drafted, tracked,
> and measured pipeline, on your own machine, for free.

| Against… | They do | We add |
|----------|---------|--------|
| Trackers (Teal, Huntr) | *log* applications + manual contacts | **capture + research + draft** the actual conversation |
| Résumé tools (Jobscan, Rezi) | optimize the *artifact* | handle the *relationship*, not just the document |
| Interview prep (Final Round, Exponent) | drill questions in isolation | (v2) prep grounded in *your* tracked conversation + the real company |
| Personal CRMs (Folk, Dex) | hold a contact timeline | AI-grounded, job-hunt-native, IT-aware |

**Differentiators that are hard to copy:** local-first/privacy (structurally opposed to SaaS
incumbents' model), and IT-domain grounding (real stacks, real fit).

## 5. Why now

- **Cheap/local LLMs** make per-message company research and drafting effectively free — the core
  cost that made this manual.
- **Distributed/remote hiring** has increased inbound recruiter volume per in-demand candidate.
- **Privacy sensitivity** around inbox/LLM data favours a local-first option.
- The workflow is **universal but unautomated** — today it is stitched together by hand across 4–5
  tools, and the inbound seam between them is exactly where everyone drops it.

## 6. Business model (deferred — a v2+ hypothesis)

v1 is **free, local, single-user** (the course MVP and the author's own tool). *If* real use validates
stickiness ([[roadmap]] exit criteria), a **freemium** model is plausible: free local core; paid for
hosted convenience, sync, or team features — within the sourced **$8–50/mo** band competitors already
sustain. Privacy stays the differentiator, not a paywall. **No monetization is assumed for the course
project.**

## 7. Why this is a strong course project

This business case directly strengthens the rubric ([[task-brief]]):
- **Problem identification + justification (20 pts):** quantified pain (time/€/frequency) **plus**
  evidence that no existing tool solves it — a defensible, non-obvious problem, not a toy.
- **AI-tool selection + justification (10 pts):** the market gap motivates *why* an AI assistant
  (research + drafting + extraction) is the right instrument, not a spreadsheet.
- The market research is itself a credible, sourced artifact that demonstrates analysis beyond a
  classroom demo.

## Related Documentation
- [[architecture-vision]] — problem economics, scope, value
- [[market-research]] — the competitive evidence behind §3
- [[roadmap]] — staged path from personal tool to product
- [[task-brief]] — how this maps to the grading rubric
