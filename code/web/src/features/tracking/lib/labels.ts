import type {
  ConversationStage,
  ConversationStatus,
  Direction,
  EmploymentType,
  FlagSeverity,
  FlagType,
  GoalFit,
  RemoteMode,
  Seniority,
} from "../types/tracking.types";

/** Turn an enum value like "in_conversation" into a human label "in conversation". */
export function humanize(value: string): string {
  return value.replace(/_/g, " ");
}

/**
 * Up-to-two-letter initials for an avatar (UI-kit `.co-avatar`). Takes the first
 * letters of the first two words ("Brownells Europe" → "BR"... actually "BE"),
 * falling back to the first two characters of a single word and "?" when empty.
 */
export function initials(value: string | null | undefined): string {
  const text = (value ?? "").trim();
  if (text.length === 0) return "?";
  const words = text.split(/\s+/).filter((word) => word.length > 0);
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return text.slice(0, 2).toUpperCase();
}

export const stageLabels: Record<ConversationStage, string> = {
  new: "New",
  researching: "Researching",
  replied: "Replied",
  in_conversation: "In conversation",
  interview: "Interview",
  offer: "Offer",
  closed: "Closed",
};

export const statusLabels: Record<ConversationStatus, string> = {
  open: "Open",
  snoozed: "Snoozed",
  closed: "Closed",
};

export const directionLabels: Record<Direction, string> = {
  inbound: "Inbound",
  outbound: "Outbound",
};

export const goalFitLabels: Record<GoalFit, string> = {
  on_target: "on target",
  below_target: "below target",
  off_target: "off target",
};

export const flagTypeLabels: Record<FlagType, string> = {
  goal_fit: "goal fit",
  profile_gap: "profile gap",
  low_confidence: "low confidence",
  ambiguous: "ambiguous",
};

/**
 * Human label for a flag severity. Rendered through a map (rather than the raw
 * enum) so the badge always shows "warn" / "info" — never a mangled substring.
 */
export const severityLabels: Record<FlagSeverity, string> = {
  info: "info",
  warn: "warn",
};

export const seniorityLabels: Record<Seniority, string> = {
  junior: "Junior",
  mid: "Mid",
  senior: "Senior",
  lead: "Lead",
  exec: "Executive",
};

export const employmentTypeLabels: Record<EmploymentType, string> = {
  perm: "Permanent",
  contract: "Contract",
  b2b: "B2B",
  other: "Other",
};

export const remoteLabels: Record<RemoteMode, string> = {
  onsite: "On-site",
  hybrid: "Hybrid",
  remote: "Remote",
};

/** All stages, in pipeline order, for select controls. */
export const stageOrder: ConversationStage[] = [
  "new",
  "researching",
  "replied",
  "in_conversation",
  "interview",
  "offer",
  "closed",
];
