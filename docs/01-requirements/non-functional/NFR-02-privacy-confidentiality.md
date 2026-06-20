# NFR-02: Privacy & Confidentiality (Local-First)

**Status:** Draft

## Quality Characteristic
**Category:** Security
**Sub-characteristic:** Confidentiality

## Priority
Critical

## Description
The user's data stays on the user's **own machine**. The app, the database, and stored files are
**self-hosted locally — never on third-party/cloud hosting we operate**. Personal content leaves the
machine only to the LLM provider the user **explicitly chooses** (their existing cloud subscription, or
a fully local model for maximum privacy) and to free web research using **non-personal queries only**.

## Rationale
The system handles sensitive data — the user's CV, recruiter messages, compensation, and a full
conversation history. The trust proposition is that this is *your* tool on *your* machine, not a SaaS
that harvests your pipeline. "Local-first" here means **app + data + storage are local**; the LLM is a
*configurable* dependency, and the user must remain in control of whether any cloud provider sees their
content.

## Measurable Criteria

**Quality-attribute scenario:**
- **Source:** a pipeline step (extraction/research/draft) processing a recruiter message
- **Stimulus:** the step needs an LLM or web call
- **Artifact:** personal data (CV text, message bodies, conversation history)
- **Environment:** normal operation, default config
- **Response:** data persists locally; only the user-selected LLM provider receives content; research sends only non-personal queries
- **Response Measure:** **0** personal-data transmissions to any party other than the user-configured LLM provider; with a local provider, **0 bytes** of personal content leave the machine

1. All persistent data (CV, messages, conversations) is stored only in the **local** PostgreSQL / local
   filesystem; no app-operated cloud storage.
2. Personal content leaves the machine **only** to the user-configured LLM provider; with a local
   provider configured, **no** personal content leaves the machine.
3. Web research transmits **only non-personal queries** (company name, role) — never CV or message bodies.
4. Secrets (LLM keys, mail credentials) are referenced via **environment variables**; repo and config
   files contain **no** secrets (verified by scan).
5. Selecting or switching to a **cloud** LLM provider is an **explicit, informed** action (a warning is shown).

## Measurement Method
- **Testing approach:** network capture during a default-config end-to-end run (assert no personal
  payload to unexpected hosts); repository/config secret scan; manual check of the provider-switch warning.
- **Tools:** local proxy / packet inspection; a secret scanner (e.g., gitleaks-style); code review.
- **Environment:** the author's local machine.
- **Frequency:** per release; secret scan on every commit.

## Affected Components
- Persistence (local PostgreSQL + files)
- LLM provider adapter ([[FR-14-pluggable-llm-provider]])
- Web-research module ([[FR-06-company-position-research-brief]])
- Configuration & secret handling

## Related Documents
- [[NFR-01-cost]] — the no-hosting / local posture (privacy ↔ cost)
- [[FR-14-pluggable-llm-provider]] — local vs cloud provider choice
- [[architecture-vision]] §6 — privacy & local-first principle
