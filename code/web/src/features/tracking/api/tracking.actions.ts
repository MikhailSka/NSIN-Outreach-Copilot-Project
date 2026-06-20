"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import type { ModelOverride } from "@/shared/api/models.actions";
import { apiUrl } from "@/shared/lib/api";

import type {
  ActionResult,
  AddMessageInput,
  AiEditInput,
  AiEditProposal,
  AiEditResult,
  AnalysisStatus,
  AnalysisStatusResult,
  AnalyzeResult,
  BriefPatch,
  ConversationPatch,
  DeleteResult,
  ExtractionPatch,
  Note,
  PatchOp,
} from "../types/tracking.types";

const stageEnum = z.enum([
  "new",
  "researching",
  "replied",
  "in_conversation",
  "interview",
  "offer",
  "closed",
]);
const statusEnum = z.enum(["open", "snoozed", "closed"]);
const outcomeEnum = z.enum(["won", "lost"]);
const directionEnum = z.enum(["inbound", "outbound"]);
const seniorityEnum = z.enum(["junior", "mid", "senior", "lead", "exec"]);
const employmentTypeEnum = z.enum(["perm", "contract", "b2b", "other"]);
const remoteEnum = z.enum(["onsite", "hybrid", "remote"]);

const conversationPatchSchema = z.object({
  stage: stageEnum.optional(),
  outcome: outcomeEnum.optional(),
  status: statusEnum.optional(),
  notes: z.string().optional(),
  nextAction: z.string().optional(),
});

const addMessageSchema = z.object({
  direction: directionEnum,
  body: z.string().trim().min(1, "A message body is required."),
  sentAt: z.string().trim().min(1).optional(),
});

const extractionPatchSchema = z.object({
  hiringCompany: z.string().nullish(),
  recruiterCompany: z.string().nullish(),
  roleTitle: z.string().nullish(),
  recruiterName: z.string().nullish(),
  seniority: seniorityEnum.nullish(),
  employmentType: employmentTypeEnum.nullish(),
  location: z.string().nullish(),
  remote: remoteEnum.nullish(),
  compensation: z.string().nullish(),
  techStack: z.array(z.string()).optional(),
  keyPoints: z.array(z.string()).optional(),
  jobUrl: z.string().nullish(),
  summary: z.string().optional(),
});

const briefPatchSchema = z.object({
  companySummary: z.string().optional(),
  companySize: z.string().optional(),
  news: z.array(z.string()).optional(),
  positionRequirements: z.array(z.string()).optional(),
  positionResponsibilities: z.array(z.string()).optional(),
  relevanceNotes: z.string().optional(),
});

const editTargetEnum = z.enum(["brief", "note", "message", "field"]);
const editOpEnum = z.enum(["set", "append"]);

const aiEditSchema = z.object({
  instruction: z.string().trim().min(1, "Describe the edit you want."),
  context: z.string().trim().optional(),
});

/**
 * One op of a confirmed AI-edit patch. The shape mirrors the backend `PatchOpModel`
 * exactly so the patch the propose endpoint returned is posted back unchanged.
 */
const patchOpSchema = z.object({
  target: editTargetEnum,
  op: editOpEnum,
  after: z.string(),
  field: z.string().nullable().default(null),
  before: z.string().default(""),
});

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
 * Update a conversation (stage / status / notes / next action / outcome) via
 * PATCH /conversations/{id}. Closing to stage=closed without an outcome returns
 * 422 from the API — that message is surfaced to the caller. Revalidates the
 * conversation detail path on success.
 */
export async function updateConversation(
  id: string,
  patch: ConversationPatch,
): Promise<ActionResult> {
  const parsed = conversationPatchSchema.safeParse(patch);
  if (!parsed.success) {
    const first = parsed.error.issues[0]?.message ?? "Invalid update.";
    return { ok: false, error: first };
  }
  const data = parsed.data;

  const payload: Record<string, unknown> = {};
  if (data.stage !== undefined) payload.stage = data.stage;
  if (data.outcome !== undefined) payload.outcome = data.outcome;
  if (data.status !== undefined) payload.status = data.status;
  if (data.notes !== undefined) payload.notes = data.notes;
  if (data.nextAction !== undefined) payload.next_action = data.nextAction;

  try {
    const res = await fetch(apiUrl(`/conversations/${id}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 422
          ? "Closing a conversation requires an outcome."
          : `Could not update the conversation (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(id));
  return { ok: true };
}

/**
 * SCHEDULE a (re)analysis pass (FR-05 extract → FR-06 research → FR-07 draft) via
 * POST /conversations/{id}/analyze. As of ADR-006 the pipeline runs on a BACKGROUND
 * task: the endpoint returns 202 with `{conversation_id, status:"analyzing"}` and the
 * UI reflects progress via the persisted `analysis_status` (the badge + watcher), not a
 * synchronous outcome. Revalidates the detail path so the header re-renders showing
 * "Analyzing…"; the watcher then refreshes again when the run finishes. A 404 means the
 * conversation is gone. Returns the new status on success.
 */
export async function analyzeConversation(
  id: string,
  override?: ModelOverride | null,
): Promise<AnalysisStatusResult> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}/analyze`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(override ?? {}),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "This conversation no longer exists."
          : `Could not start the analysis (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const data = (await res.json()) as { status?: unknown };
    revalidatePath(detailPath(id));
    return { ok: true, status: toAnalysisStatus(data.status) };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/** Normalize an unknown wire value to a known AnalysisStatus, defaulting to "ready". */
function toAnalysisStatus(value: unknown): AnalysisStatus {
  return value === "analyzing" || value === "failed" ? value : "ready";
}

/**
 * Read a conversation's async-pipeline status (ADR-006) via
 * GET /conversations/{id}/analysis-status — the cheap endpoint the AnalysisStatusWatcher
 * polls (~2s). Returns the normalized `status`; persists nothing, so there is no
 * revalidation here. A 404 (conversation gone) is surfaced as a hard error so the
 * watcher stops polling. The watcher itself calls `router.refresh()` when the status
 * flips away from "analyzing".
 */
export async function getAnalysisStatus(id: string): Promise<AnalysisStatusResult> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}/analysis-status`), {
      method: "GET",
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "This conversation no longer exists."
          : `Could not read the analysis status (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const data = (await res.json()) as { status?: unknown };
    return { ok: true, status: toAnalysisStatus(data.status) };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Run company research on demand (FR-06) via POST /conversations/{id}/research —
 * the separate "Research company" action, distinct from import (which extracts only).
 * Reuses the existing extraction; a 422 means the conversation isn't analyzed yet.
 * Revalidates the detail path so the brief panel refreshes.
 */
export async function researchCompany(
  id: string,
  override?: ModelOverride | null,
): Promise<AnalyzeResult> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}/research`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(override ?? {}),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 422
          ? "Analyze the conversation first, then research the company."
          : `Could not research the company (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const data = (await res.json()) as {
      conversation_id: string;
      has_extraction: boolean;
      has_brief: boolean;
      has_draft: boolean;
      errors?: string[];
    };
    revalidatePath(detailPath(id));
    return {
      ok: true,
      outcome: {
        conversationId: data.conversation_id,
        hasExtraction: data.has_extraction,
        hasBrief: data.has_brief,
        hasDraft: data.has_draft,
        errors: Array.isArray(data.errors) ? data.errors : [],
      },
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Append a verbatim message to the thread via POST /conversations/{id}/messages.
 * The backend recomputes needs_response from the new last-message direction.
 * Revalidates the detail path on success.
 */
export async function addMessage(
  id: string,
  input: AddMessageInput,
): Promise<ActionResult> {
  const parsed = addMessageSchema.safeParse(input);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid message." };
  }
  const data = parsed.data;

  const payload: Record<string, unknown> = {
    direction: data.direction,
    body: data.body,
  };
  if (data.sentAt !== undefined) payload.sent_at = data.sentAt;

  try {
    const res = await fetch(apiUrl(`/conversations/${id}/messages`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      return {
        ok: false,
        error: await readApiError(res, `Could not add the message (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(id));
  return { ok: true };
}

/**
 * Hand-edit the structured extraction via PATCH /conversations/{id}/extraction.
 * Only the provided fields are sent; the backend sets `edited_by_user=true`,
 * which lets the user correct an "Unknown company". Revalidates the detail path.
 */
export async function editExtraction(
  id: string,
  fields: ExtractionPatch,
): Promise<ActionResult> {
  const parsed = extractionPatchSchema.safeParse(fields);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid edit." };
  }
  const data = parsed.data;

  // Map only the supplied camelCase fields to their snake_case backend keys.
  const payload: Record<string, unknown> = {};
  if (data.hiringCompany !== undefined) payload.hiring_company = data.hiringCompany;
  if (data.recruiterCompany !== undefined) payload.recruiter_company = data.recruiterCompany;
  if (data.roleTitle !== undefined) payload.role_title = data.roleTitle;
  if (data.recruiterName !== undefined) payload.recruiter_name = data.recruiterName;
  if (data.seniority !== undefined) payload.seniority = data.seniority;
  if (data.employmentType !== undefined) payload.employment_type = data.employmentType;
  if (data.location !== undefined) payload.location = data.location;
  if (data.remote !== undefined) payload.remote = data.remote;
  if (data.compensation !== undefined) payload.compensation = data.compensation;
  if (data.techStack !== undefined) payload.tech_stack = data.techStack;
  if (data.keyPoints !== undefined) payload.key_points = data.keyPoints;
  if (data.jobUrl !== undefined) payload.job_url = data.jobUrl;
  if (data.summary !== undefined) payload.summary = data.summary;

  if (Object.keys(payload).length === 0) {
    return { ok: false, error: "Nothing to update." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${id}/extraction`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "There is nothing to edit yet — run Analyze first."
          : `Could not save the details (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(id));
  return { ok: true };
}

/**
 * Hand-edit the research brief via PATCH /conversations/{id}/brief. Only the
 * provided fields are sent (mapped to snake_case); list fields go as arrays.
 * Lets the user correct the company summary / requirements / responsibilities
 * surfaced by FR-06. Revalidates the detail path on success.
 */
export async function editBrief(id: string, fields: BriefPatch): Promise<ActionResult> {
  const parsed = briefPatchSchema.safeParse(fields);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid edit." };
  }
  const data = parsed.data;

  // Map only the supplied camelCase fields to their snake_case backend keys.
  const payload: Record<string, unknown> = {};
  if (data.companySummary !== undefined) payload.company_summary = data.companySummary;
  if (data.companySize !== undefined) payload.company_size = data.companySize;
  if (data.news !== undefined) payload.news = data.news;
  if (data.positionRequirements !== undefined) {
    payload.position_requirements = data.positionRequirements;
  }
  if (data.positionResponsibilities !== undefined) {
    payload.position_responsibilities = data.positionResponsibilities;
  }
  if (data.relevanceNotes !== undefined) payload.relevance_notes = data.relevanceNotes;

  if (Object.keys(payload).length === 0) {
    return { ok: false, error: "Nothing to update." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${id}/brief`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "There is no brief to edit yet — run Analyze first."
          : `Could not save the brief (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(id));
  return { ok: true };
}

/**
 * Permanently delete a conversation and all its child records via
 * DELETE /conversations/{id} (FR-18). The backend cascade removes its messages,
 * extraction, brief, drafts, flags and stage events. On success the caller
 * navigates back to the pipeline list; the list path is revalidated so the row
 * disappears. A 404 is treated as success (already gone). The detail path is NOT
 * revalidated — it no longer exists.
 */
export async function deleteConversation(id: string): Promise<DeleteResult> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}`), {
      method: "DELETE",
      cache: "no-store",
    });
    // 204 = deleted; 404 = already gone — both are success from the user's view.
    if (!res.ok && res.status !== 404) {
      return {
        ok: false,
        error: await readApiError(res, `Could not delete the conversation (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath("/conversations");
  return { ok: true };
}

// --- FR-19 AI-assisted edit ----------------------------------------------------

interface PatchOpDto {
  target: PatchOp["target"];
  op: PatchOp["op"];
  after: string;
  field: string | null;
  before: string;
}

interface AiEditResponseDto {
  grounded: boolean;
  refusal_reason: string | null;
  proposed_patch: PatchOpDto[];
}

/** Map the backend ai-edit response (snake_case) to the camelCase view-model. */
function mapAiEdit(dto: AiEditResponseDto): AiEditProposal {
  return {
    grounded: dto.grounded,
    refusalReason: dto.refusal_reason ?? null,
    proposedPatch: (dto.proposed_patch ?? []).map((op) => ({
      target: op.target,
      op: op.op,
      after: op.after,
      field: op.field ?? null,
      before: op.before ?? "",
    })),
  };
}

/**
 * Propose an AI-assisted edit (FR-19) via POST /conversations/{id}/ai-edit —
 * preview only, persists NOTHING. Returns either a grounded `proposedPatch` the
 * user previews + confirms, or a refusal (`grounded=false` + `refusalReason`,
 * NFR-06). A provider failure degrades to a refusal server-side, not a 500. A 404
 * means the conversation no longer exists.
 */
export async function proposeAiEdit(
  id: string,
  input: AiEditInput,
): Promise<AiEditResult> {
  const parsed = aiEditSchema.safeParse(input);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid instruction." };
  }
  const data = parsed.data;

  const payload: Record<string, unknown> = { instruction: data.instruction };
  if (data.context && data.context.length > 0) payload.context = data.context;

  try {
    const res = await fetch(apiUrl(`/conversations/${id}/ai-edit`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "This conversation no longer exists."
          : `Could not propose the edit (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const dto = (await res.json()) as AiEditResponseDto;
    // A propose persists nothing, so there is no revalidation here.
    return { ok: true, proposal: mapAiEdit(dto) };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Apply a CONFIRMED AI-edit patch (FR-19) via POST /conversations/{id}/ai-edit/apply.
 * Sends the exact ops the propose step returned under `patch`; the backend replays
 * them onto the brief / note / thread / scalar field (no LLM call). 422 when the
 * patch is empty, malformed, or targets an off-limits field; 404 when the
 * conversation is gone. Revalidates the detail path so the change is reflected.
 */
export async function applyAiEdit(
  id: string,
  patch: PatchOp[],
): Promise<AiEditResult> {
  const parsed = z.array(patchOpSchema).min(1, "There is nothing to apply.").safeParse(patch);
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid patch." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${id}/ai-edit/apply`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patch: parsed.data }),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 404
          ? "This conversation no longer exists."
          : `Could not apply the edit (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const dto = (await res.json()) as AiEditResponseDto;
    revalidatePath(detailPath(id));
    return { ok: true, proposal: mapAiEdit(dto) };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

const addNoteSchema = z.object({
  body: z.string().trim().min(1, "A note body is required."),
  tags: z.array(z.string().trim()).default([]),
});

/**
 * Add a note to a conversation via POST /conversations/{id}/notes. Surfaces 422
 * (empty body) inline. Revalidates the conversation detail path on success.
 */
export async function addNote(
  conversationId: string,
  body: string,
  tags: string[],
): Promise<ActionResult & { note?: Note }> {
  const parsed = addNoteSchema.safeParse({ body, tags });
  if (!parsed.success) {
    return { ok: false, error: parsed.error.issues[0]?.message ?? "Invalid note." };
  }

  try {
    const res = await fetch(apiUrl(`/conversations/${conversationId}/notes`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body: parsed.data.body, tags: parsed.data.tags }),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 422
          ? "Note body must not be empty."
          : `Could not add the note (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
    const dto = (await res.json()) as {
      id: string;
      conversation_id: string;
      body: string;
      tags: string[];
      created_at: string | null;
    };
    revalidatePath(detailPath(conversationId));
    return {
      ok: true,
      note: {
        id: dto.id,
        conversationId: dto.conversation_id,
        body: dto.body,
        tags: dto.tags,
        createdAt: dto.created_at,
      },
    };
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }
}

/**
 * Delete a note via DELETE /notes/{noteId} (404 → treat as already gone).
 * Revalidates the conversation detail path on success.
 */
export async function deleteNote(
  noteId: string,
  conversationId: string,
): Promise<ActionResult> {
  try {
    const res = await fetch(apiUrl(`/notes/${noteId}`), {
      method: "DELETE",
      cache: "no-store",
    });
    // 204 = deleted; 404 = already gone — both are success.
    if (!res.ok && res.status !== 404) {
      return {
        ok: false,
        error: await readApiError(res, `Could not delete the note (${res.status}).`),
      };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(conversationId));
  return { ok: true };
}

/**
 * Archive a conversation by setting status=closed via PATCH /conversations/{id}.
 * (Status close does not require an outcome — only a stage close does.)
 * Revalidates the detail path on success.
 */
export async function archiveConversation(id: string): Promise<ActionResult> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "closed" }),
      cache: "no-store",
    });
    if (!res.ok) {
      const fallback =
        res.status === 422
          ? "Closing a conversation requires an outcome."
          : `Could not archive the conversation (${res.status}).`;
      return { ok: false, error: await readApiError(res, fallback) };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath(detailPath(id));
  return { ok: true };
}
