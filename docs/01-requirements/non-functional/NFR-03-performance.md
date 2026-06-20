# NFR-03: End-to-End Handling Time

**Status:** Draft

## Quality Characteristic
**Category:** Performance Efficiency
**Sub-characteristic:** Time Behavior

## Priority
High

## Description
Handling one recruiter message end-to-end — capture → extract → research → draft → logged — must be
fast enough to replace the manual process, with no manual research.

## Rationale
The product's core promise is collapsing the **~90-minute** manual handling cost to **~5 minutes**
([[architecture-vision]] §7). If a single message took materially longer, the time-saving value — the
whole reason to use the tool — would evaporate. The 5-minute figure is the success criterion from the
Vision; the sub-budgets keep the slow steps (LLM extraction, web research) in check.

## Measurable Criteria

**Quality-attribute scenario:**
- **Source:** the user processing one captured message
- **Stimulus:** the pipeline is triggered
- **Artifact:** capture → extract → research → draft → log pipeline
- **Environment:** normal single-user operation, with a **capable provider** (the user's cloud subscription or a sufficiently fast local model)
- **Response:** the pipeline completes and the conversation is logged
- **Response Measure:** wall-clock **< 5 min**; extraction **< ~15 s**; research brief **< ~30 s**

1. End-to-end (capture → logged) completes in **< 5 minutes** with no manual research.
2. Structured extraction completes in **< ~15 s** (provider-dependent).
3. Company/position research brief completes in **< ~30 s** (provider-dependent).

> **Note:** targets assume a capable provider. A small local-only model is **best-effort** against these
> numbers and may exceed them — which is *why* the default provider is the user's existing subscription
> (see [[NFR-01-cost]]).

## Measurement Method
- **Testing approach:** timed runs on **≥ 3 realistic** recruiter messages; record wall-clock per stage.
- **Tools:** built-in stage timing / logs; a stopwatch for the full flow.
- **Environment:** the author's local machine with the default provider configured.
- **Frequency:** per release; spot-checked during the demo dry-run.

## Affected Components
- Pipeline orchestrator
- Extractor ([[FR-05-structured-extraction]])
- Research module ([[FR-06-company-position-research-brief]])
- LLM provider adapter ([[FR-14-pluggable-llm-provider]])

## Related Documents
- [[architecture-vision]] §7 — the < 5 min success criterion
- [[NFR-01-cost]] — provider choice that makes this achievable
- [[NFR-04-reliability]] — what happens when a slow step fails/times out
