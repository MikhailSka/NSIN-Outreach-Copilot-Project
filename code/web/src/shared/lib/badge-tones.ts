// Centralised semantic colour-coding for domain enums, mapped onto the shared
// Badge tones. One source of truth so stages, statuses, goal-fit and flag
// severity look identical everywhere they appear (dashboard, list, detail).

import type { BadgeTone } from "@/shared/components/ui/Badge";

/**
 * Pipeline stage → tone.
 * new→blue · researching→amber · replied→indigo · in_conversation→violet ·
 * interview→purple · offer→green · closed→slate.
 */
export const stageTones: Record<string, BadgeTone> = {
  new: "blue",
  researching: "amber",
  replied: "indigo",
  in_conversation: "violet",
  interview: "purple",
  offer: "green",
  closed: "slate",
};

/** Conversation status → tone. open→green · snoozed→amber · closed→slate. */
export const statusTones: Record<string, BadgeTone> = {
  open: "green",
  snoozed: "amber",
  closed: "slate",
};

/** Goal-fit verdict → tone. on_target→green · below_target→amber · off_target→red. */
export const goalFitTones: Record<string, BadgeTone> = {
  on_target: "green",
  below_target: "amber",
  off_target: "red",
};

/** Flag severity → tone. warn→amber · info→slate. */
export const severityTones: Record<string, BadgeTone> = {
  warn: "amber",
  info: "slate",
};

/** The "needs reply" cue is always amber. */
export const needsReplyTone: BadgeTone = "amber";

/** Channel → tone (used for the per-row channel chip). */
export const channelTones: Record<string, BadgeTone> = {
  email: "blue",
  linkedin: "indigo",
  other: "slate",
};

/** Look up a stage tone, defaulting to neutral for unknown values. */
export function stageTone(stage: string): BadgeTone {
  return stageTones[stage] ?? "neutral";
}

/** Look up a status tone, defaulting to neutral for unknown values. */
export function statusTone(status: string): BadgeTone {
  return statusTones[status] ?? "neutral";
}

/** Look up a goal-fit tone, defaulting to neutral for unknown values. */
export function goalFitTone(verdict: string): BadgeTone {
  return goalFitTones[verdict] ?? "neutral";
}

/** Look up a flag-severity tone, defaulting to slate. */
export function severityTone(severity: string): BadgeTone {
  return severityTones[severity] ?? "slate";
}

/** Look up a channel tone, defaulting to slate. */
export function channelTone(channel: string): BadgeTone {
  return channelTones[channel] ?? "slate";
}
