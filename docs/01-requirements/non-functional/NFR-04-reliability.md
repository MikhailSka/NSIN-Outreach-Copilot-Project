# NFR-04: Graceful Degradation & No Data Loss

**Status:** Draft

## Quality Characteristic
**Category:** Reliability
**Sub-characteristic:** Fault Tolerance (with Recoverability)

## Priority
High

## Description
When an external dependency fails — the LLM provider, web research, or the database — the system
degrades gracefully, never loses captured data, and (for the demo) has a recorded fallback.

## Rationale
The pipeline depends on services that fail in normal use: an LLM endpoint can be down, a job link can
be unreachable, the network can drop mid-demo. The tool must remain useful in those moments rather than
crash or lose a recruiter message. The rubric explicitly rewards a plan-B and penalizes a demo that
dies on a flaky network — so resilience is both a quality goal and a graded one.

## Measurable Criteria

**Quality-attribute scenario:**
- **Source:** an external dependency (LLM provider / web / DB)
- **Stimulus:** it is unavailable, errors, or times out
- **Artifact:** the pipeline and the stored data
- **Environment:** degraded mode
- **Response:** continue where possible, fall back, or fail loudly — without losing data
- **Response Measure:** drafting still completes when research fails; **0** lost messages/conversations on a DB error

1. If web research fails or times out, a **draft is still produced** (the brief is flagged absent) —
   verified by disabling research.
2. If the primary LLM provider is unavailable, the system uses a **configured fallback** provider, or
   returns a **clear error** while **retaining** all captured data (no partial/corrupt state).
3. A database write failure is **surfaced** to the user and the input is **retained for retry** — a
   message/conversation is **never silently dropped**.
4. A **recorded demo video** (2–3 min) exists as the network plan-B for the live demo.

## Measurement Method
- **Testing approach:** fault injection — disable the research module, point the LLM at an unreachable
  endpoint, and simulate a DB write error; assert each documented response.
- **Tools:** config toggles / mocks for the failure modes; manual verification.
- **Environment:** the author's local machine.
- **Frequency:** per release; the demo video re-recorded before submission.

## Affected Components
- Pipeline orchestrator
- LLM provider adapter + fallback ([[FR-14-pluggable-llm-provider]])
- Research module ([[FR-06-company-position-research-brief]])
- Persistence layer ([[FR-09-conversation-tracker]])

## Related Documents
- [[FR-07-tailored-reply-draft]] — drafting proceeds without a brief
- [[FR-09-conversation-tracker]] — "DB error surfaced, no silent loss"
- [[task-brief]] — the rubric's plan-B requirement
