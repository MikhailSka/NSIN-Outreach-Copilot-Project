"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";

import { apiUrl } from "@/shared/lib/api";

import type { ActionResult, GoalsInput } from "../types/profile.types";

const goalsSchema = z.object({
  targetRoles: z.array(z.string().trim().min(1)),
  avoidRoles: z.array(z.string().trim().min(1)),
  priorities: z.array(z.string().trim().min(1)),
  dealBreakers: z.array(z.string().trim().min(1)),
  allowStrategicExceptions: z.boolean(),
  notes: z.string().trim().optional(),
});

const docTypeSchema = z.enum(["cv", "cover_letter", "other"]);

/**
 * Forward an uploaded document to the backend as multipart/form-data. The form
 * MUST carry a `file` field and a `doc_type` field to match the backend
 * `POST /documents` contract.
 */
export async function uploadDocument(formData: FormData): Promise<ActionResult> {
  const file = formData.get("file");
  if (!(file instanceof File) || file.size === 0) {
    return { ok: false, error: "Please choose a file to upload." };
  }

  const docTypeParsed = docTypeSchema.safeParse(formData.get("doc_type"));
  if (!docTypeParsed.success) {
    return { ok: false, error: "Please choose a document type." };
  }

  const forwarded = new FormData();
  forwarded.append("file", file, file.name);
  forwarded.append("doc_type", docTypeParsed.data);

  try {
    const res = await fetch(apiUrl("/documents"), {
      method: "POST",
      body: forwarded,
      cache: "no-store",
    });
    if (!res.ok) {
      return { ok: false, error: `Upload failed (${res.status}).` };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath("/setup");
  return { ok: true };
}

/** Delete an uploaded document by id via `DELETE /documents/{id}`, then revalidate. */
export async function deleteDocument(id: string): Promise<ActionResult> {
  if (!id) {
    return { ok: false, error: "Missing document id." };
  }

  try {
    const res = await fetch(apiUrl(`/documents/${id}`), {
      method: "DELETE",
      cache: "no-store",
    });
    if (!res.ok) {
      return { ok: false, error: `Delete failed (${res.status}).` };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath("/setup");
  return { ok: true };
}

/** Validate goals input with Zod, persist via PUT /goals, then revalidate the setup page. */
export async function saveGoals(input: GoalsInput): Promise<ActionResult> {
  const parsed = goalsSchema.safeParse(input);
  if (!parsed.success) {
    return { ok: false, error: "Some goal fields are invalid." };
  }
  const data = parsed.data;

  const payload = {
    target_roles: data.targetRoles,
    avoid_roles: data.avoidRoles,
    priorities: data.priorities,
    deal_breakers: data.dealBreakers,
    allow_strategic_exceptions: data.allowStrategicExceptions,
    notes: data.notes && data.notes.length > 0 ? data.notes : null,
  };

  try {
    const res = await fetch(apiUrl("/goals"), {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) {
      return { ok: false, error: `Saving goals failed (${res.status}).` };
    }
  } catch {
    return { ok: false, error: "Could not reach the backend." };
  }

  revalidatePath("/setup");
  return { ok: true };
}
