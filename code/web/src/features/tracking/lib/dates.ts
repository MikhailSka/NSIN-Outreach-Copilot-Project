import type { Message } from "../types/tracking.types";

/**
 * Format an ISO timestamp as a short calendar date (e.g. "31 May 2026") for list
 * rows and headers. Returns the raw value unchanged if it can't be parsed, and an
 * empty string for null/undefined so callers can render nothing.
 *
 * FR-09: the date shown to the user is the message's **real source/event date**
 * (`sent_at`), never the ingest/insert time.
 */
export function formatEventDate(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/**
 * The conversation's **event date**: the latest message's `sent_at` (FR-09) — the
 * same real source date the backend list now orders by. Messages arrive ordered by
 * `sent_at` ascending, so the last one is newest; we still scan defensively in case
 * ordering ever changes. Returns null when the thread is empty (the caller falls
 * back, e.g. to the conversation's own dates).
 */
export function latestEventDate(messages: Message[]): string | null {
  let latest: string | null = null;
  let latestMs = Number.NEGATIVE_INFINITY;
  for (const message of messages) {
    const ms = new Date(message.sentAt).getTime();
    if (!Number.isNaN(ms) && ms >= latestMs) {
      latestMs = ms;
      latest = message.sentAt;
    }
  }
  return latest;
}
