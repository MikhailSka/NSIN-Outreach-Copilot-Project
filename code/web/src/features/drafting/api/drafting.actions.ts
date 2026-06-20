"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import type { ModelOverride } from "@/shared/api/models.actions";
import { apiUrl } from "@/shared/lib/api";

import type { ActionResult, DraftTone } from "../types/drafting.types";

const toneEnum = z.enum(["warm_professional", "formal", "casual"]);

const editBodySchema = z.string().min(1, "The reply cannot be empty.");
const sendBodySchema = z.string().trim().min(1, "There is nothing to mark as sent.");

/** The conversation detail path whose RSC cache we refresh after a mutation. */
function detailPath(conversationId: string): string {
  return `/conversations/${conversationId}`;
}

/** Best-effort extraction of a FastAPI error body (422 detail or {error}). */
async function readApiError(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as {
      detail?: unknown;
      error?: unknown;
      message?: unknown;
    };
    const { detail } = data;
    if (typeof detail === "string" && detail.length > 0) return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string" && first.msg.length > 0) return first.msg;
    }
    if (typeof data.error === "string" && data.error.length > 0) return data.error;
    if (typeof data.message === "string" && data.message.length > 0) return data.message;
  } catch {
    // non-JSON body — fall through to the fallback
  }
  return fallback;
}

/**
 * Store the user's inline edit of the current draft (FR-15) via
 * PATCH /conversations/{id}/draft. The revision is kept as `edited_body` with
 * `edited_by_user=true`; the original generated body is preserved server-side.
 * Revalidates the conversation detail path on success.
 */
export async function editDraft(
  conversationId: string,
  editedBody: string,
): Promise<ActionResult> {
  const parsed = editBodySchema.safeParse(editedBody);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid edit." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${conversationId}/draft`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ edited_body: parsed.data }),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "There is no draft to edit yet."
          : `Could not save the edit (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(conversationId));
  return { ok: true };
}

/**
 * Re-draft the reply in a new tone (FR-07) via
 * POST /conversations/{id}/draft/regenerate. The LLM runs server-side; when there
 * is no active profile to ground the draft the API answers 422 ("No active
 * profile") — that message is surfaced verbatim to the caller. Revalidates the
 * conversation detail path on success.
 */
export async function regenerateDraft(
  conversationId: string,
  tone: DraftTone,
  override?: ModelOverride | null,
): Promise<ActionResult> {
  const parsed = toneEnum.safeParse(tone);
  if (!parsed.success) {
    return { ok: false, error: "Unknown tone." };
  }

  try {
    const res = await fetch(
      apiUrl(`/conversations/${conversationId}/draft/regenerate`),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tone: parsed.data, ...(override ?? {}) }),
        cache: "no-store",
      },
    );
    if (!res.ok) {
      const fallback =
        res.status === 422
          ? "No active profile to ground the draft."
          : `Could not regenerate the draft (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(conversationId));
  return { ok: true };
}

/**
 * Mark the user's approved reply as sent (FR-15) via
 * POST /conversations/{id}/send. The app appends `final_body` verbatim as an
 * outbound message, clears needs_response, and advances the stage
 * new/researching → replied; it never transmits anything itself. Revalidates the
 * conversation detail path on success.
 */
export async function markSent(
  conversationId: string,
  finalBody: string,
): Promise<ActionResult> {
  const parsed = sendBodySchema.safeParse(finalBody);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Nothing to send." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${conversationId}/send`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ final_body: parsed.data }),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "This conversation no longer exists."
          : `Could not mark the reply as sent (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(conversationId));
  return { ok: true };
}
