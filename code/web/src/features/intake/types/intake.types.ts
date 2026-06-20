// Domain view-models for the intake feature (FR-03).

export type MessageSource = "linkedin" | "email" | "other";

/** The history-import depths offered on first Gmail sync (FR-02 / ADR-014). */
export const IMPORT_DEPTHS = [50, 100, 1000] as const;
export type ImportDepth = (typeof IMPORT_DEPTHS)[number];

/** Input shape for the pasteMessage server action. */
export interface PasteMessageInput {
  body: string;
  source: MessageSource;
  senderName?: string;
  senderEmail?: string;
  jobUrl?: string;
  /**
   * The message's real source date (FR-03), sent as `message_date`. The paste form
   * defaults it to today and lets the user back-date it; omitted means the backend
   * defaults to now. Accepts a calendar date (YYYY-MM-DD) or a full ISO timestamp.
   */
  messageDate?: string;
}

/** Result of the pasteMessage Server Action. */
export type PasteMessageResult =
  | { ok: true; conversationId: string }
  | { ok: false; error: string };

/**
 * Result of the incremental `syncGmail` action (FR-02 / ADR-014). On success it
 * carries the per-cycle counts: `captured` recruitment messages opened a
 * conversation, `discarded` non-recruitment noise was read and thrown away,
 * `skipped` were already ingested. A failure (e.g. 503 when Gmail isn't connected)
 * carries the backend's message.
 */
export type GmailSyncResult =
  | { ok: true; captured: number; discarded: number; skipped: number }
  | { ok: false; error: string };

/**
 * Result of `startGmailSync` (FR-02 / ADR-014) — kicks off the BACKGROUND incremental
 * sync and returns at once. `ok` only means it was *scheduled*; live progress + the
 * final outcome come from {@link getSyncProgress}. A failure (couldn't reach the
 * backend) carries the message.
 */
export type SyncStartResult = { ok: true } | { ok: false; error: string };

/**
 * A snapshot of the background incremental sync (FR-02 / ADR-014), read by the poller.
 * `running` while in flight; `processed` of `found` messages routed so far (`found === 0`
 * → indeterminate bar); the three buckets break down the routed messages; `done` flips
 * true when the sync finishes, `ok` says success vs failure, and `error` carries the
 * reason on failure (e.g. Gmail auth expired). Parsed defensively, so it never throws —
 * an unreachable backend resolves to a not-running, not-done snapshot.
 */
export interface SyncProgressView {
  running: boolean;
  processed: number;
  found: number;
  captured: number;
  discarded: number;
  skipped: number;
  done: boolean;
  ok: boolean;
  error: string | null;
}

/** The "fetch more history" depth presets offered after the first sync (FR-02 / ADR-014). */
export const BACKFILL_DEPTHS = [10, 50, 200] as const;
export type BackfillDepth = (typeof BACKFILL_DEPTHS)[number];

/** Per-stage counts of the staged import, driving the progress bar (ADR-014). */
export interface ImportCounts {
  total: number;
  pending: number;
  relevant: number;
  notRelevant: number;
  analyzed: number;
  done: boolean;
}

/** Result of one Stage-1 (Load) batch. */
export type ImportLoadResult =
  | {
      ok: true;
      loaded: number;
      target: number;
      nextPageToken: string | null;
      done: boolean;
    }
  | { ok: false; error: string };

/** Result of one Stage-2/3 (Triage / Analyze) batch. */
export type ImportStageResult =
  | { ok: true; processed: number; counts: ImportCounts; done: boolean }
  | { ok: false; error: string };

/** Result of reading the import status (the per-stage counts). */
export type ImportStatusResult =
  | { ok: true; counts: ImportCounts }
  | { ok: false; error: string };
