import type { ActionId } from "../types/settings.types";

/**
 * Human-facing labels + one-line descriptions for each canonical AI action
 * (ADR-015). Display copy is a UI concern, decoupled from the stable action ids —
 * so renaming a label here never touches persistence.
 */
export const ACTION_LABELS: Record<ActionId, { label: string; description: string }> = {
  filter: {
    label: "Relevance filter",
    description: "Decides whether an incoming message is a real opportunity (bulk triage).",
  },
  extract: {
    label: "Extraction",
    description: "Pulls the structured opportunity details out of a message.",
  },
  research: {
    label: "Company research",
    description: "Builds the company + position research brief.",
  },
  draft: {
    label: "Reply draft",
    description: "Writes the tailored reply draft.",
  },
  ai_edit: {
    label: "AI edit",
    description: "Applies your instruction to rewrite a conversation.",
  },
};
