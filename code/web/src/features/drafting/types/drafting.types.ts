// Domain view-models for the drafting feature (FR-07 review + FR-15 send-assist).
// Mirror the backend drafting contract (DraftResponse). Field names are camelCase;
// the tone union matches the backend `DraftTone` StrEnum values verbatim.

/** Register the reply is written in (FR-07). Matches backend `DraftTone`. */
export type DraftTone = "warm_professional" | "formal" | "casual";

/**
 * The persisted reply draft for a conversation (FR-07), including the FR-15
 * revision fields. `editedBody` holds the user's inline edit when
 * `editedByUser` is true; the original generated `body` is always preserved.
 */
export interface Draft {
  id: string;
  conversationId: string;
  body: string;
  tone: DraftTone;
  lengthTarget: number;
  includedPoints: string[];
  editedBody: string | null;
  editedByUser: boolean;
  isCurrent: boolean;
  generatedAt: string | null;
}

/** Typed result returned by every drafting Server Action. */
export type ActionResult =
  | { ok: true }
  | { ok: false; error: string };
