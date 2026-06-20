import type { Draft } from "../../../types/drafting.types";

export interface DraftReviewProps {
  /** The conversation the draft belongs to (used by the Server Actions). */
  conversationId: string;
  /** The current draft, or null when none has been generated yet. */
  draft: Draft | null;
}
