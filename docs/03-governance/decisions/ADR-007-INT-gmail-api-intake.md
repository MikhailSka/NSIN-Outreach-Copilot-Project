# ADR-007: Gmail API (OAuth, Read-Only) for Email Capture

**Status:** Accepted

## Decision

Email auto-capture uses the **Gmail API over OAuth with a read-only scope**. **Manual paste**
([[FR-03-manual-paste-intake]]) is the primary, always-available intake; Gmail auto-capture
([[FR-02-email-auto-capture]]) is an **additive enhancement** built on top.

## Context

Email is one of the two dominant channels ([[architecture-vision]] §1). The owner only needs their own
Gmail account. Google is phasing out IMAP "app passwords" / less-secure access, making IMAP a shrinking
path for Gmail specifically. Least-privilege handling of mailbox data is required
([[NFR-02-privacy-confidentiality]]). Because paste intake already covers the demo and the core flow,
email capture is a "Should", not a blocker.

## Consequences

**Positive**
- Secure, future-proof, Google-supported; read-only means the mailbox is never modified (least privilege).

**Negative**
- One-time OAuth setup is more involved than an IMAP password.

**Neutral**
- Gmail-specific; another provider would need its own adapter — acceptable, since mail sits behind a port ([[ADR-003-ARCH-modular-monolith-hexagonal]]).

## Alternatives Considered

**IMAP + app password** — Pros: universal across providers, simplest to code. Cons: Google is
deprecating it; less secure; cross-provider universality isn't needed (owner uses Gmail).
Why rejected: a shrinking, less-secure path for the only account that matters here.
**Full-mailbox OAuth scope** — Pros: more capability. Cons: violates least privilege. Why rejected:
read-only is sufficient for capture.

## Related Documentation
- [[FR-02-email-auto-capture]] · [[FR-03-manual-paste-intake]] — the two intake paths
- [[NFR-02-privacy-confidentiality]] — least-privilege, read-only
- [[ADR-003-ARCH-modular-monolith-hexagonal]] — mail is an adapter behind a port

<!--
@meta
id: ADR-007-INT
domain: integration
scope: global
tags: [gmail, oauth, imap, email, intake, read-only]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
