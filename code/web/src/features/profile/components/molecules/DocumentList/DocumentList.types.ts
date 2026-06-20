import type { Document } from "../../../types/profile.types";

export interface DocumentListProps {
  /** Every uploaded grounding document, newest first. */
  documents: Document[];
}
