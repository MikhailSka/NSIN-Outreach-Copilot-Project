# NFR-05: Low-Friction Operation

**Status:** Draft

## Quality Characteristic
**Category:** Usability
**Sub-characteristic:** Operability (with Learnability)

## Priority
High

## Description
The tool must be low-effort to set up and, above all, low-effort to **keep current** — capturing and
updating a conversation must take minimal manual work.

## Rationale
The user already abandoned a manual ~90-entry tracker **because updating it was too much work** for the
inflow ([[FR-09-conversation-tracker]]). If this tool reintroduces that friction, it will be abandoned
the same way. Low operational friction is therefore not a nicety — it is the difference between a tool
that is used and one that is not.

## Measurable Criteria
1. **First-run setup** (install dependencies, configure the provider + database, launch) completes in
   **≤ ~10 minutes** following the README.
2. Taking a newly captured message to a **logged conversation** requires **no manual re-typing** of the
   message content (capture/paste → pipeline → stored verbatim).
3. Updating a conversation's **stage or status** is a **single action** in the dashboard.
4. The **"needs response" queue** shows what is owed a reply **without any manual bookkeeping**.

## Measurement Method
- **Testing approach:** time a fresh setup end-to-end; run a task-based walkthrough counting the actions
  required to (a) log a pasted message and (b) update a status; confirm zero content re-entry.
- **Tools:** stopwatch; action/click count; a short usability checklist.
- **Environment:** a clean environment on the target Windows machine.
- **Frequency:** per release; re-timed before the demo.

## Affected Components
- Next.js dashboard ([[FR-12-pipeline-dashboard]])
- Intake ([[FR-03-manual-paste-intake]])
- Tracker ([[FR-09-conversation-tracker]])
- Setup documentation (README)

## Related Documents
- [[FR-09-conversation-tracker]] — the "comfortable to keep updated" requirement
- [[NFR-07-maintainability]] — setup/hand-over docs that this depends on
