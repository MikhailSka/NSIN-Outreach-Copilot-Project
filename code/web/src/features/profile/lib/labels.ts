// Presentation labels for the profile feature (FR-01).

import type { DocType } from "../types/profile.types";

/** Human labels for document types, used in the doc-type badge and the upload select. */
export const docTypeLabels: Record<DocType, string> = {
  cv: "CV",
  cover_letter: "Cover letter",
  other: "Other",
};

/** The doc-type options offered in the upload select, in display order. */
export const docTypeOptions: ReadonlyArray<{ value: DocType; label: string }> = [
  { value: "cv", label: docTypeLabels.cv },
  { value: "cover_letter", label: docTypeLabels.cover_letter },
  { value: "other", label: docTypeLabels.other },
];
