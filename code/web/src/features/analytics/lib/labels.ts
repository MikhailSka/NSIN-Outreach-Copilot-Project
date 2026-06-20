// Presentation labels for analytics enums (FR-13). Keeps display strings out of
// the chart components so they stay purely structural.

import type { ActionType, AnalyticsChannel, ConversationStatus } from "../types/analytics.types";

/** Turn a snake_case stage/key into a human label ("in_conversation" → "In conversation"). */
export function humanizeStage(stage: string): string {
  const spaced = stage.replace(/_/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export const channelLabels: Record<AnalyticsChannel, string> = {
  email: "Email",
  linkedin: "LinkedIn",
  other: "Other",
};

/** Channel slice palette — indigo/blue/violet, matching the app accent family. */
export const channelColors: Record<AnalyticsChannel, string> = {
  email: "#3b82f6", // blue-500
  linkedin: "#4f46e5", // indigo-600
  other: "#8b5cf6", // violet-500
};

export const statusLabels: Record<ConversationStatus, string> = {
  open: "Open",
  snoozed: "Snoozed",
  closed: "Closed",
};

/** Status-bar palette (green = open, amber = snoozed, slate = closed). */
export const statusColors: Record<ConversationStatus, string> = {
  open: "#059669", // emerald-600
  snoozed: "#d97706", // amber-600
  closed: "#64748b", // slate-500
};

/**
 * Human labels for the value-bearing action types (FR-13). Keeps the raw
 * persistence ids (`ai_edit`, `message_added`, …) out of the UI so the
 * per-action breakdown reads in plain English.
 */
export const actionTypeLabels: Record<ActionType, string> = {
  filter: "Relevance triage",
  // Extraction is credited as a ~1-min "structuralization" now, not a big saving.
  extract: "Structuring",
  research: "Company research",
  draft: "Reply draft",
  ai_edit: "AI edit",
  import: "Imported message",
  message_added: "Message added",
  note_added: "Note added",
};

/**
 * Human label for an action type, falling back to a humanized id for any value
 * the backend adds before the frontend catches up (never throws on the UI path).
 */
export function actionTypeLabel(actionType: string): string {
  return actionTypeLabels[actionType as ActionType] ?? humanizeStage(actionType);
}
