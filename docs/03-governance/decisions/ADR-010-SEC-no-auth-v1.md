# ADR-010: No Application Authentication in v1

**Status:** Accepted

## Decision

v1 has **no application-level authentication**. It runs **locally for a single user**, bound to
**localhost**; the operating-system user account is the security boundary. Real authentication is
**deferred to productization**.

## Context

v1 is explicitly a single-user, local tool ([[architecture-vision]] §5), and all data stays on the
owner's machine ([[NFR-02-privacy-confidentiality]]). Adding login/accounts would introduce complexity
and an attack surface for no v1 benefit. Multi-user is a [[roadmap]] (v2+) concern.

## Consequences

**Positive**
- Simpler system; no credential storage, sessions, or auth flows to secure.

**Negative**
- The app is **not safe to expose beyond localhost** as-is — it must not be hosted publicly without first adding auth.

**Neutral**
- Productizing (multi-user) will require introducing authentication and per-user data isolation.

## Alternatives Considered

**Single-user local password** — Pros: a token gesture of protection. Cons: friction with no real
benefit on a personal machine. Why rejected: the OS account already guards local access.
**Full authentication (accounts, sessions)** — Pros: needed for multi-user. Cons: significant work
irrelevant to v1. Why rejected: a v2 concern.

## Related Documentation
- [[NFR-02-privacy-confidentiality]] — local, single-user data posture
- [[architecture-vision]] §5 — single-user scope
- [[roadmap]] — multi-user + auth is a future step

<!--
@meta
id: ADR-010-SEC
domain: security
scope: global
tags: [auth, single-user, localhost, v1-scope]
status: accepted
date: 2026-05-31
supersedes: []
superseded-by: null
-->
