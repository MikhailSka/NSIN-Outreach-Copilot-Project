// Domain view-models for the profile feature (FR-01).
// Mirror the backend DocumentResponse / GoalsResponse contracts.

/** The kind of grounding document. Matches the backend StrEnum verbatim. */
export type DocType = "cv" | "cover_letter" | "other";

/** One uploaded grounding document (CV, cover letter, or other). */
export interface Document {
  id: string;
  filename: string;
  docType: DocType;
  format: string;
  isActive: boolean;
  parsedAt: string;
  textLength: number;
}

export interface Goals {
  id: string;
  targetRoles: string[];
  avoidRoles: string[];
  priorities: string[];
  dealBreakers: string[];
  allowStrategicExceptions: boolean;
  notes: string | null;
  updatedAt: string;
}

/** Input shape for the saveGoals server action (camelCase, mapped to the API payload). */
export interface GoalsInput {
  targetRoles: string[];
  avoidRoles: string[];
  priorities: string[];
  dealBreakers: string[];
  allowStrategicExceptions: boolean;
  notes?: string;
}

/** Typed result returned by profile Server Actions. */
export type ActionResult<T = undefined> =
  | ({ ok: true } & (T extends undefined ? object : T))
  | { ok: false; error: string };
