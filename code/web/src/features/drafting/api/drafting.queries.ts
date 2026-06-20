import { apiUrl } from "@/shared/lib/api";

import type { Draft, DraftTone } from "../types/drafting.types";

/** Backend DTO for `GET /conversations/{id}/draft` (snake_case). */
interface DraftDto {
  id: string;
  conversation_id: string;
  body: string;
  tone: DraftTone;
  length_target: number;
  included_points: string[];
  edited_body: string | null;
  edited_by_user: boolean;
  is_current: boolean;
  generated_at: string | null;
}

/** Map the backend draft DTO to the camelCase view-model. */
function mapDraft(dto: DraftDto): Draft {
  return {
    id: dto.id,
    conversationId: dto.conversation_id,
    body: dto.body,
    tone: dto.tone,
    lengthTarget: dto.length_target,
    includedPoints: dto.included_points,
    editedBody: dto.edited_body,
    editedByUser: dto.edited_by_user,
    isCurrent: dto.is_current,
    generatedAt: dto.generated_at,
  };
}

/**
 * Server-side read of the conversation's current reply draft (FR-07).
 * Returns null when none exists (the API answers 404).
 */
export async function getDraft(conversationId: string): Promise<Draft | null> {
  const res = await fetch(apiUrl(`/conversations/${conversationId}/draft`), {
    cache: "no-store",
  });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Failed to load draft for ${conversationId} (${res.status})`);
  }
  const dto = (await res.json()) as DraftDto;
  return mapDraft(dto);
}
