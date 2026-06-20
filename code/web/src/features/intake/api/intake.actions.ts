"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { apiUrl } from "@/shared/lib/api";

import type {
  ImportCounts,
  ImportLoadResult,
  ImportStageResult,
  ImportStatusResult,
  GmailSyncResult,
  PasteMessageInput,
  PasteMessageResult,
  SyncProgressView,
  SyncStartResult,
} from "../types/intake.types";

const pasteSchema = z.object({
  body: z.string().trim().min(1, "Message body is required."),
  source: z.enum(["linkedin", "email", "other"]),
  senderName: z.string().trim().optional(),
  senderEmail: z.string().trim().email().optional().or(z.literal("")),
  jobUrl: z.string().trim().url().optional().or(z.literal("")),
  messageDate: z.string().trim().optional(),
});

interface MessageCreatedDto {
  conversation_id: string;
}

/**
 * Normalize the paste date into the `message_date` the backend accepts (FR-03).
 * A bare calendar date (YYYY-MM-DD) is anchored to midday UTC so the chosen day is
 * preserved across time zones (matching the thread add-message convention); a value
 * that already carries a time is passed through. Empty → undefined (backend = now).
 */
function toMessageDate(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  if (!trimmed) return undefined;
  return /^\d{4}-\d{2}-\d{2}$/.test(trimmed) ? `${trimmed}T12:00:00Z` : trimmed;
}

/**
 * Validate a pasted message and create a conversation via POST /messages.
 * On success returns the new conversation id so the UI can confirm/link.
 */
export async function pasteMessage(input: PasteMessageInput): Promise<PasteMessageResult> {
  const parsed = pasteSchema.safeParse(input);
  if (!parsed.success) {
    const first = parsed.error.issues[0]?.message ?? "Invalid message.";
    return { ok: false, error: first };
  }
  const data = parsed.data;

  const payload = {
    body: data.body,
    source: data.source,
    sender_name: data.senderName && data.senderName.length > 0 ? data.senderName : undefined,
    sender_email: data.senderEmail && data.senderEmail.length > 0 ? data.senderEmail : undefined,
    job_url: data.jobUrl && data.jobUrl.length > 0 ? data.jobUrl : undefined,
    // FR-03 source date: the user-chosen (or default-today) message date. Omitted
    // when blank so the backend defaults it to now.
    message_date: toMessageDate(data.messageDate),
  };

  try {
    const res = await fetch(apiUrl("/messages"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      return { ok: false, error: `Could not save the message (${res.status}).` };
    }
    const dto = (await res.json()) as MessageCreatedDto;
    revalidatePath("/new");
    return { ok: true, conversationId: dto.conversation_id };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

interface PollResultDto {
  captured?: number;
  discarded?: number;
  skipped?: number;
  detail?: unknown;
}

/**
 * Incremental Gmail sync — POST /intake/poll pulls only mail after the stored cursor.
 * Refreshes the dashboard so the captured count updates. A 503 (Gmail not connected)
 * becomes ok=false with the backend's message — paste intake still works.
 */
export async function syncGmail(): Promise<GmailSyncResult> {
  try {
    const res = await fetch(apiUrl("/intake/poll"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    const data = (await res.json().catch(() => ({}))) as PollResultDto;
    if (!res.ok) {
      const detail =
        typeof data.detail === "string" && data.detail.length > 0
          ? data.detail
          : `Gmail sync failed (${res.status}).`;
      return { ok: false, error: detail };
    }
    revalidatePath("/");
    return {
      ok: true,
      captured: data.captured ?? 0,
      discarded: data.discarded ?? 0,
      skipped: data.skipped ?? 0,
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

// --- FR-02 / ADR-014: BACKGROUND incremental sync (start + progress poll) ----
//
// The non-blocking counterpart to `syncGmail`: `startGmailSync` schedules the sync on
// the backend and returns at once; the UI then polls `getSyncProgress` for a live
// progress bar and the final outcome (mirroring the SET-2 background-pull pattern).
// `syncGmail` above is kept for the Settings "Check / Poll now" affordance and as a
// blocking fallback.

/**
 * Start the BACKGROUND incremental sync — POST /intake/sync/start. Returns once the
 * sync has been scheduled (not when it finishes); the caller then polls
 * {@link getSyncProgress}. A missing Gmail connection is NOT an error here — the
 * background task records it on the progress snapshot, so it surfaces via the poll.
 * Only an unreachable backend comes back as `ok: false`.
 */
export async function startGmailSync(): Promise<SyncStartResult> {
  try {
    const res = await fetch(apiUrl("/intake/sync/start"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) {
      const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
      return { ok: false, error: readApiError(res, data) };
    }
    return { ok: true };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Poll the background sync's progress via GET /intake/sync/progress. Always resolves
 * to a typed {@link SyncProgressView}, parsed defensively (missing fields fall back to
 * safe defaults). An unreachable backend comes back as a not-running, done snapshot
 * carrying the error so the poller can stop and surface it, never throwing. Read-only —
 * no revalidatePath. When `done` flips true with a capture, the caller refreshes the
 * dashboard so the new conversations show.
 */
export async function getSyncProgress(): Promise<SyncProgressView> {
  try {
    const res = await fetch(apiUrl("/intake/sync/progress"), { cache: "no-store" });
    if (!res.ok) {
      return {
        running: false,
        processed: 0,
        found: 0,
        captured: 0,
        discarded: 0,
        skipped: 0,
        done: true,
        ok: false,
        error: `Could not read sync progress (${res.status}).`,
      };
    }
    const data = (await res.json()) as {
      running?: boolean;
      processed?: number;
      found?: number;
      captured?: number;
      discarded?: number;
      skipped?: number;
      done?: boolean;
      ok?: boolean;
      error?: string | null;
    };
    return {
      running: Boolean(data.running),
      processed: typeof data.processed === "number" ? data.processed : 0,
      found: typeof data.found === "number" ? data.found : 0,
      captured: typeof data.captured === "number" ? data.captured : 0,
      discarded: typeof data.discarded === "number" ? data.discarded : 0,
      skipped: typeof data.skipped === "number" ? data.skipped : 0,
      done: Boolean(data.done),
      ok: Boolean(data.ok),
      error: data.error ?? null,
    };
  } catch {
    return {
      running: false,
      processed: 0,
      found: 0,
      captured: 0,
      discarded: 0,
      skipped: 0,
      done: true,
      ok: false,
      error: "Could not reach the backend.",
    };
  }
}

// --- FR-02 / ADR-014: staged history import (load → triage → analyze) -------
//
// Each call does ONE bounded unit of work — a page of loads, a batch of triage, or a
// single message's deep analysis — so every request stays short enough to finish
// within the runtime's fetch timeout on a fast (Gemini) or a slow (Ollama) model. The
// client loops these, advancing the progress bar; a stalled call surfaces as an error
// the user can Resume from (the unfinished rows are retried, never duplicated).

interface CountsDto {
  total?: number;
  pending?: number;
  relevant?: number;
  not_relevant?: number;
  analyzed?: number;
  done?: boolean;
}

function toCounts(dto: CountsDto): ImportCounts {
  return {
    total: dto.total ?? 0,
    pending: dto.pending ?? 0,
    relevant: dto.relevant ?? 0,
    notRelevant: dto.not_relevant ?? 0,
    analyzed: dto.analyzed ?? 0,
    done: Boolean(dto.done),
  };
}

/** Stage 1 (Load): stage one page of raw messages. Loop until `done`. */
export async function importLoad(
  limit: number,
  pageToken?: string | null,
): Promise<ImportLoadResult> {
  try {
    const res = await fetch(apiUrl("/intake/gmail/import/load"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ limit, page_token: pageToken ?? null }),
      cache: "no-store",
    });
    const data = (await res.json().catch(() => ({}))) as {
      loaded?: number;
      target?: number;
      next_page_token?: string | null;
      done?: boolean;
      detail?: unknown;
    };
    if (!res.ok) {
      return { ok: false, error: readApiError(res, data) };
    }
    return {
      ok: true,
      loaded: data.loaded ?? 0,
      target: data.target ?? limit,
      nextPageToken: data.next_page_token ?? null,
      done: Boolean(data.done),
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

async function importStage(path: string): Promise<ImportStageResult> {
  try {
    const res = await fetch(apiUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    const data = (await res.json().catch(() => ({}))) as {
      processed?: number;
      counts?: CountsDto;
      done?: boolean;
      detail?: unknown;
    };
    if (!res.ok) {
      return { ok: false, error: readApiError(res, data) };
    }
    return {
      ok: true,
      processed: data.processed ?? 0,
      counts: toCounts(data.counts ?? {}),
      done: Boolean(data.done),
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/** Stage 2 (Triage): classify one batch of pending rows. Loop until none pending. */
export async function importTriage(): Promise<ImportStageResult> {
  return importStage("/intake/gmail/import/triage");
}

/** Stage 3 (Analyze): deep-analyze one relevant row. Loop until none relevant. */
export async function importAnalyze(): Promise<ImportStageResult> {
  const result = await importStage("/intake/gmail/import/analyze");
  if (result.ok && result.done) revalidatePath("/");
  return result;
}

/** Read the per-stage counts (drives the progress bar; also enables resume). */
export async function getImportStatus(): Promise<ImportStatusResult> {
  try {
    const res = await fetch(apiUrl("/intake/gmail/import/status"), {
      cache: "no-store",
    });
    const data = (await res.json().catch(() => ({}))) as CountsDto;
    if (!res.ok) {
      return { ok: false, error: `Could not read import status (${res.status}).` };
    }
    return { ok: true, counts: toCounts(data) };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Unite split conversations by extracted identity (FR-11) — POST /intake/dedupe. Run
 * after a history import completes: the same opportunity arriving as separate threads
 * from different senders is merged into one conversation. Idempotent + best-effort — a
 * failure is swallowed (the import already succeeded). Returns how many were merged.
 */
export async function dedupeConversations(): Promise<{ ok: boolean; merged: number }> {
  try {
    const res = await fetch(apiUrl("/intake/dedupe"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
    });
    if (!res.ok) return { ok: false, merged: 0 };
    const data = (await res.json().catch(() => ({}))) as { merged?: number };
    if ((data.merged ?? 0) > 0) revalidatePath("/");
    return { ok: true, merged: data.merged ?? 0 };
  } catch {
    return { ok: false, merged: 0 };
  }
}

function readApiError(res: Response, data: { detail?: unknown }): string {
  if (typeof data.detail === "string" && data.detail.length > 0) return data.detail;
  return `Request failed (${res.status}).`;
}
