# NFR-06: Correctness & No Hallucination

**Status:** Draft

## Quality Characteristic
**Category:** Functional Suitability
**Sub-characteristic:** Functional Correctness (with Appropriateness)

## Priority
Critical

## Description
The assistant must be trustworthy: extracted data is schema-valid, absent information is never
fabricated, uncertainty is flagged, and the assistant abstains rather than inventing when it lacks
grounding.

## Rationale
Outputs drive real decisions and real replies to recruiters; a fabricated compensation figure or an
invented "match" is worse than a blank field. Trust is the product. The rubric also explicitly rewards
demonstrating an **out-of-scope question → refusal, not hallucination**, making this both a quality goal
and a graded one.

## Measurable Criteria

**Quality-attribute scenario:**
- **Source:** a recruiter message, or a question the data can't answer
- **Stimulus:** extraction or drafting is generated
- **Artifact:** extraction output + draft
- **Environment:** normal operation
- **Response:** produce schema-valid output; null for missing; abstain/flag when ungrounded
- **Response Measure:** **100%** of stored extractions schema-valid (after ≤ 1 retry); **0** fabricated values for absent fields across the test set

1. Every **stored extraction validates** against the schema (with **one** automatic retry); persistent
   failures are **flagged for manual review**, not stored as guesses.
2. On a hand-labeled fixture set, fields **absent** from the message are **null in 100%** of cases — no
   fabrication.
3. An **out-of-scope / unanswerable** question produces an **abstention or flag**, demonstrable live.
4. **Low-confidence** fields and **profile gaps** are flagged per [[FR-08-gap-confidence-highlighting]].

## Measurement Method
- **Testing approach:** automated schema-validation assertions on extractor output; a small hand-labeled
  fixture set (~10 messages) checking null-vs-fabricated per field; a scripted out-of-scope prompt in the
  demo dry-run.
- **Tools:** schema validator (e.g., a Pydantic-style model); fixture test set; manual review.
- **Environment:** the author's local machine.
- **Frequency:** per release; the out-of-scope case rehearsed before the demo.

## Affected Components
- Extractor ([[FR-05-structured-extraction]])
- Drafting ([[FR-07-tailored-reply-draft]])
- Fit / flagging ([[FR-08-gap-confidence-highlighting]])
- LLM provider adapter ([[FR-14-pluggable-llm-provider]])

## Related Documents
- [[FR-05-structured-extraction]] — schema-validated, never-fabricate rule
- [[FR-08-gap-confidence-highlighting]] — uncertainty surfaced, not hidden
- [[task-brief]] — rubric "refuses instead of hallucinating"
