# Data Architecture — Outreach Copilot

**TOGAF Phase C (Data) · PostgreSQL ([[ADR-005-DATA-postgresql-datastore]]) · Status: Draft · 2026-05-31**

Single PostgreSQL database, **backend-owned** (the frontend reads via the API). The schema is derived
from the FR Data Requirements. DBML below is the source of truth; it renders on dbdiagram.io and
converts to SQL via `@dbml/cli`.

## Key modeling decisions

- **Curated vs AI-raw are separate.** `conversations` holds the user-curated pipeline record
  (company/role/stage/status, editable); `extractions` holds the AI-extracted structured data with
  per-field confidence. Kept apart so user edits and AI re-runs don't clobber each other ([[FR-05-structured-extraction]], [[FR-09-conversation-tracker]]).
- **Messages are verbatim.** `messages.body` stores the exact text. `conversation_id` is **nullable** so
  FR-04's skipped, "not-relevant" mail can be retained in a bucket without belonging to a thread ([[FR-04-outreach-pre-filter]]).
- **`needs_response` is derived but stored** (latest message inbound with no later outbound) for fast
  "what do I owe" queries ([[FR-09-conversation-tracker]]).
- **`stage_events` is append-only** and powers the funnel analytics ([[FR-10-pipeline-stages-direction]], [[FR-13-analytics-metrics]]).
- **`conversations.analysis_status` is persisted** (`ready` | `analyzing` | `failed`, default `ready`) so the async background pipeline's progress survives navigation/refresh and the UI can poll it ([[ADR-006-ARCH-synchronous-pipeline]]). Existing/seeded rows backfill to `ready`.
- **`action_event` is the append-only analytics log** (FR-13): one row per value-bearing action, weighted later by a per-action baseline. `conversation_id` is nullable with `ON DELETE SET NULL` so the time-saved history survives a conversation delete; `occurred_at` is the **event date** (bucketing key), `created_at` is insert audit only ([[FR-13-analytics-metrics]]).
- **`app_settings` is a single-row runtime config** (provider/model/keys, `ollama_device`, the per-action `llm_action_config`, and the Gmail OAuth client/token/cursor). It is read per call so a change takes effect without a restart ([[FR-14-pluggable-llm-provider]], [[ADR-011-INFRA-in-app-ollama-management]]). Secrets are plain text (local-first, single-user) and are **never returned over the API** — the HTTP layer exposes only `*_key_set` / `gmail_connected` booleans.
- **Multi-valued AI fields** (`tech_stack`, `key_points`, `sources`, requirements, `confidence`) are
  **JSONB** — in v1 they are read as blobs, not queried per element. Promote to child tables only if querying needs it later.
- **UUID PKs**; `created_at` / `updated_at` on business tables. `direction` carries `inbound` (v1) with
  `outbound` reserved for v2 ([[FR-10-pipeline-stages-direction]]).
- **Unique-when-present** (contact email, message external_id) uses a plain `unique` index — Postgres
  treats NULLs as distinct, so multiple NULLs are allowed while non-NULL values stay unique.

## Entity relationships

`contacts` 1—N `conversations` 1—N `messages` · `conversations` 1—1 `extractions` · 1—1 `research_briefs`
· 1—N `drafts` · 1—N `flags` · 1—N `stage_events`. `profiles` and `goals` are effectively singletons
(single-user v1).

## Schema (DBML)

```dbml
Project outreach_copilot {
  database_type: 'PostgreSQL'
  Note: '''
    Outreach Copilot — single-user, local v1.
    Backend (FastAPI) is the only writer; frontend reads via the API.
    Curated pipeline (conversations) is separated from AI-raw artifacts.
  '''
}

// ---------- Enums ----------
Enum channel {
  email
  linkedin
  other
}

// v1 uses inbound; outbound reserved for v2
Enum direction {
  inbound
  outbound
}

Enum conversation_status {
  open
  snoozed
  closed
}

// inbound stage set (v1)
Enum conversation_stage {
  new
  researching
  replied
  in_conversation
  interview
  offer
  closed
}

Enum conversation_outcome {
  won
  lost
}

Enum message_source {
  email
  paste
  import
  manual
}

// FR-04 relevance gate
Enum message_category {
  recruitment
  invoice
  marketplace
  newsletter
  sales
  personal
  other
}

Enum seniority {
  junior
  mid
  senior
  lead
  exec
}

Enum employment_type {
  perm
  contract
  b2b
  other
}

Enum remote_mode {
  onsite
  hybrid
  remote
}

Enum outreach_intent {
  new_role
  follow_up
  screening
  other
}

Enum draft_tone {
  warm_professional
  formal
  casual
}

Enum flag_type {
  goal_fit
  profile_gap
  low_confidence
  ambiguous
}

Enum flag_verdict {
  on_target
  below_target
  off_target
}

Enum flag_severity {
  info
  warn
}

Enum profile_format {
  pdf
  docx
  md
}

// FR-13 / ADR-016 — value-bearing actions logged for the time-saved metric.
// The five AI actions (== ADR-015) plus the non-AI value events.
Enum action_event_type {
  filter
  extract
  research
  draft
  ai_edit
  import
  message_added
  note_added
}

// ---------- Profile & goals (FR-01) ----------
Table profiles {
  id uuid [pk, default: `gen_random_uuid()`]
  filename varchar(255) [not null]
  format profile_format [not null]
  raw_text text [not null, note: 'Extracted CV/experience text; the about-me grounding']
  is_active boolean [not null, default: true, note: 'Exactly one active profile in v1']
  parsed_at timestamptz [not null, default: `now()`]
  created_at timestamptz [not null, default: `now()`]
  updated_at timestamptz [not null, default: `now()`]
  indexes {
    is_active
  }
  Note: 'Uploaded experience document (FR-01). New upload deactivates the previous.'
}

Table goals {
  id uuid [pk, default: `gen_random_uuid()`]
  target_roles jsonb [not null, note: 'string array; primary fit signal (FR-08)']
  avoid_roles jsonb [note: 'string array; deprioritize, never reject']
  priorities jsonb [note: 'string array; remote, comp, growth']
  deal_breakers jsonb
  allow_strategic_exceptions boolean [not null, default: true]
  notes text
  created_at timestamptz [not null, default: `now()`]
  updated_at timestamptz [not null, default: `now()`]
  Note: 'Owner goals (FR-01). Effectively a singleton in single-user v1.'
}

// ---------- Pipeline core ----------
Table contacts {
  id uuid [pk, default: `gen_random_uuid()`]
  name varchar(255)
  recruiter_company varchar(255) [note: 'Agency or sender org']
  email varchar(255) [note: 'Strong match key for dedupe (FR-11)']
  linkedin_url varchar(512)
  created_at timestamptz [not null, default: `now()`]
  updated_at timestamptz [not null, default: `now()`]
  indexes {
    email [unique, name: 'uniq_contacts_email']
  }
}

Table conversations {
  id uuid [pk, default: `gen_random_uuid()`]
  contact_id uuid [ref: > contacts.id, not null]
  hiring_company varchar(255) [note: 'Real employer (client if via agency); curated']
  role_title varchar(255)
  channel channel [not null]
  direction direction [not null, default: 'inbound']
  status conversation_status [not null, default: 'open']
  stage conversation_stage [not null, default: 'new']
  outcome conversation_outcome [note: 'Required when stage = closed']
  needs_response boolean [not null, default: false, note: 'Derived: latest msg inbound, no later outbound']
  analysis_status varchar(12) [not null, default: 'ready', note: 'Async pipeline status (ADR-006): ready | analyzing | failed']
  next_action varchar(255)
  notes text
  created_at timestamptz [not null, default: `now()`]
  updated_at timestamptz [not null, default: `now()`]
  indexes {
    contact_id
    (status, needs_response) [name: 'idx_conv_status_needs']
    stage
    direction
    updated_at
  }
  Note: 'Curated pipeline record (FR-09/FR-10). One per opportunity.'
}

Table messages {
  id uuid [pk, default: `gen_random_uuid()`]
  conversation_id uuid [ref: > conversations.id, note: 'NULL = skipped/not-relevant bucket (FR-04)']
  direction direction [not null]
  channel channel [not null]
  body text [not null, note: 'Verbatim; never summarized away']
  source message_source [not null]
  external_id varchar(255) [note: 'Email dedupe key; unique when present']
  sent_at timestamptz [not null]
  ingested_at timestamptz [not null, default: `now()`]
  is_recruitment boolean [note: 'FR-04 gate; NULL = unclassified']
  category message_category [note: 'Why a message was skipped, if not recruitment']
  classification_confidence decimal(3,2)
  classified_by varchar(120) [note: 'model or prompt id; audit']
  processed boolean [not null, default: false, note: 'Idempotency guard']
  indexes {
    conversation_id
    (conversation_id, sent_at) [name: 'idx_msg_thread_order']
    external_id [unique, name: 'uniq_msg_external']
    is_recruitment
  }
  Note: 'Full verbatim thread (FR-09) plus relevance-gate fields (FR-04).'
}

// ---------- AI-raw artifacts ----------
Table extractions {
  id uuid [pk, default: `gen_random_uuid()`]
  conversation_id uuid [ref: - conversations.id, not null, note: '1:1 current understanding']
  source_message_id uuid [ref: > messages.id, note: 'Inbound message this was extracted from']
  hiring_company varchar(255)
  recruiter_company varchar(255)
  is_via_agency boolean [note: 'recruiting-for-our-client detected']
  role_title varchar(255)
  recruiter_name varchar(255)
  seniority seniority
  employment_type employment_type
  location varchar(255)
  remote remote_mode
  compensation varchar(255) [note: 'Verbatim text or range']
  tech_stack jsonb [note: 'string array']
  key_points jsonb [note: 'string array; draft grounding']
  job_url varchar(512)
  intent outreach_intent
  summary varchar(280) [not null]
  confidence jsonb [not null, note: 'per-field 0..1; drives FR-08']
  edited_by_user boolean [not null, default: false, note: 'User correction overrides AI']
  created_at timestamptz [not null, default: `now()`]
  updated_at timestamptz [not null, default: `now()`]
  indexes {
    source_message_id
  }
  Note: 'AI-extracted structured data (FR-05). User-editable; never fabricated.'
}

Table research_briefs {
  id uuid [pk, default: `gen_random_uuid()`]
  conversation_id uuid [ref: - conversations.id, not null, note: '1:1 per conversation']
  researched_company varchar(255) [not null, note: 'Real employer (client if via agency)']
  company_summary text
  company_size varchar(120)
  news jsonb [note: 'dated items']
  sources jsonb [not null, note: 'array of {title,url}; every claim cited']
  position_source_url varchar(512)
  position_requirements jsonb
  position_responsibilities jsonb
  relevance_notes text [note: 'profile/goal vs role mapping']
  fit_flags jsonb [note: 'feeds FR-08']
  generated_at timestamptz [not null, default: `now()`]
  Note: 'Company plus position brief (FR-06).'
}

Table drafts {
  id uuid [pk, default: `gen_random_uuid()`]
  conversation_id uuid [ref: > conversations.id, not null]
  body text [not null, note: 'AI-generated draft']
  tone draft_tone [not null, default: 'warm_professional']
  length_target int [not null, default: 150]
  included_points jsonb [note: 'fit points used; traceability']
  edited_body text [note: 'User-edited final version']
  edited_by_user boolean [not null, default: false]
  is_current boolean [not null, default: true, note: 'Latest active draft']
  generated_at timestamptz [not null, default: `now()`]
  indexes {
    conversation_id
    (conversation_id, is_current) [name: 'idx_draft_current']
  }
  Note: 'Reply drafts (FR-07). 1:N keeps regeneration/edit history.'
}

Table flags {
  id uuid [pk, default: `gen_random_uuid()`]
  conversation_id uuid [ref: > conversations.id, not null]
  type flag_type [not null]
  verdict flag_verdict [note: 'goal_fit only: on/below/off target']
  target varchar(255) [not null, note: 'field, requirement, or role']
  message varchar(500) [not null, note: 'Human-readable advice']
  severity flag_severity [not null, default: 'info']
  user_note text [note: 'User-added context that augments the draft']
  dismissed boolean [not null, default: false]
  created_at timestamptz [not null, default: `now()`]
  indexes {
    conversation_id
    (conversation_id, type) [name: 'idx_flag_conv_type']
  }
  Note: 'Advisory fit/gap/confidence flags (FR-08). Never filters; only informs.'
}

Table stage_events {
  id bigint [pk, increment]
  conversation_id uuid [ref: > conversations.id, not null]
  from_stage conversation_stage [note: 'NULL on creation']
  to_stage conversation_stage [not null]
  at timestamptz [not null, default: `now()`]
  indexes {
    conversation_id
    (conversation_id, at) [name: 'idx_stage_events_seq']
  }
  Note: 'Append-only stage history (FR-10). Source for the funnel (FR-13).'
}

// ---------- Analytics log ----------
Table action_event {
  id uuid [pk, default: `gen_random_uuid()`]
  action_type action_event_type [not null]
  conversation_id uuid [ref: > conversations.id, note: 'Nullable; ON DELETE SET NULL — history survives a conversation delete (ADR-016)']
  occurred_at timestamptz [not null, note: 'EVENT date (bucketing/"today" key) — not insert time']
  created_at timestamptz [not null, default: `now()`, note: 'Insert audit only']
  indexes {
    occurred_at [name: 'ix_action_event_occurred_at']
    action_type [name: 'ix_action_event_action_type']
  }
  Note: 'Append-only value-action log (FR-13 / ADR-016). Time-saved = Σ baseline[type].(manual − assisted).'
}

// ---------- Runtime settings (single row) ----------
Table app_settings {
  id uuid [pk, default: `gen_random_uuid()`]
  llm_provider varchar(50) [not null, default: 'fake', note: 'Global provider (FR-14): fake | ollama | gemini']
  llm_model varchar(120) [not null, default: 'claude-sonnet-4', note: 'Global model id']
  ollama_base_url varchar(255) [not null, default: 'http://host.docker.internal:11434']
  ollama_device varchar(10) [not null, default: 'gpu', note: 'Bundled-engine device (ADR-011): gpu | cpu; supersedes the OLLAMA_DEVICE env var']
  anthropic_api_key varchar(255) [note: 'Optional cloud key; stored write-only, never returned by the API']
  gemini_api_key varchar(255) [note: 'Optional cloud key; stored write-only, never returned by the API']
  llm_action_config jsonb [note: 'Sparse per-action overrides (FR-14/ADR-015): action_id -> {provider?, model?, prompt?}; NULL/{} = use the global default']
  gmail_client_id text [note: 'FR-02 Gmail OAuth client id (ADR-013)']
  gmail_client_secret text [note: 'FR-02 Gmail OAuth client secret; never returned by the API']
  gmail_token text [note: 'FR-02 authorized-user token JSON; never returned by the API. NULL = not connected']
  gmail_poll_cursor text [note: 'FR-02 incremental-sync resume point (ADR-014); NULL = never synced']
  updated_at timestamptz [not null, default: `now()`]
  Note: 'Single-row runtime LLM + Gmail config (SET-1/FR-14/FR-02). Read per call so a change takes effect without restart. Secrets are plain text (local-first) and never returned over the API.'
}

// ---------- Logical groups ----------
TableGroup profile_and_goals {
  profiles
  goals
}

TableGroup pipeline {
  contacts
  conversations
  messages
}

TableGroup ai_artifacts {
  extractions
  research_briefs
  drafts
  flags
}

TableGroup history {
  stage_events
  action_event
}

TableGroup config {
  app_settings
}
```

## Related Documentation
- [[ADR-005-DATA-postgresql-datastore]] — why Postgres, backend-owned
- [[FR-09-conversation-tracker]] · [[FR-10-pipeline-stages-direction]] — tracker + stages
- [[FR-05-structured-extraction]] · [[FR-06-company-position-research-brief]] · [[FR-07-tailored-reply-draft]] · [[FR-08-gap-confidence-highlighting]] — the AI artifacts
- [[FR-13-analytics-metrics]] — the `action_event` log feeds the time-saved metric
- [[FR-14-pluggable-llm-provider]] · [[ADR-011-INFRA-in-app-ollama-management]] — the `app_settings` runtime config (provider/model/keys, `ollama_device`, per-action overrides)
- [[ADR-006-ARCH-synchronous-pipeline]] — `conversations.analysis_status` and the async pipeline that sets it
- [[application-architecture]] — how the modules read/write these tables
