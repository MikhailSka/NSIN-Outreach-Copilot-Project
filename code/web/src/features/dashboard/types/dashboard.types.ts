// View-models for the dashboard feature. The dashboard COMPOSES reads from the
// backend, so it owns its OWN minimal types for the fields it consumes — it does
// NOT import features/analytics or features/tracking internals (it reads only a
// few fields from each, and decoupling keeps the dashboard insulated from
// unrelated shape changes in those features).

/** Channel a conversation arrived on. Matches the backend StrEnum verbatim. */
export type DashboardChannel = "email" | "linkedin" | "other";

/** Pipeline stage of a conversation. Matches the backend StrEnum verbatim. */
export type DashboardStage =
  | "new"
  | "researching"
  | "replied"
  | "in_conversation"
  | "interview"
  | "offer"
  | "closed";

/** One row of the "Needs your reply" table. */
export interface NeedsReplyItem {
  id: string;
  hiringCompany: string | null;
  roleTitle: string | null;
  channel: DashboardChannel;
  /** Recruiter / contact name when known; shown in the "Recruiter or channel" column. */
  recruiterName: string | null;
  stage: DashboardStage;
  updatedAt: string;
}

/** One point on the analytics volume-over-time series (only the fields we read). */
export interface VolumePoint {
  date: string; // "YYYY-MM-DD"
  count: number;
}

/** The compact, four-stat view-model rendered by the stats strip. */
export interface DashboardStats {
  needsReply: number;
  activeConversations: number;
  reachedOutThisMonth: number;
  minutesSaved: number;
}

/** One incomplete setup step, rendered as a dashboard banner. */
export interface SetupTask {
  id: "profile" | "model" | "gmail";
  title: string;
  description: string;
  ctaHref: string;
  ctaLabel: string;
}

/** Gmail sync state driving the dashboard's history-import prompt (FR-02 / ADR-014). */
export interface GmailDashboardState {
  /** Gmail is connected (a token is held). */
  connected: boolean;
  /** At least one sync has run (a poll cursor is set). */
  backfilled: boolean;
}

/**
 * The single highest-priority needs-reply conversation, surfaced as the
 * dashboard's "Suggested reply" hero with its AI draft inline.
 */
export interface DashboardTopReply {
  conversationId: string;
  hiringCompany: string | null;
  roleTitle: string | null;
  recruiterName: string | null;
  channel: DashboardChannel;
  /** Effective AI draft body (user edit preferred), or null when none exists yet. */
  draftBody: string | null;
}

/** Goal-fit verdict on a conversation (matches the backend StrEnum). */
export type DashboardGoalFit = "on_target" | "below_target" | "off_target";

/** Conversation status (matches the backend StrEnum). */
export type DashboardStatus = "open" | "snoozed" | "closed";

/** One row of the dashboard's Conversations preview list. */
export interface DashboardConversation {
  id: string;
  hiringCompany: string | null;
  roleTitle: string | null;
  channel: DashboardChannel;
  stage: DashboardStage;
  status: DashboardStatus;
  needsResponse: boolean;
  goalFit: DashboardGoalFit | null;
  summary: string | null;
  /** Event date (last message) when known, else the row update time. */
  date: string;
}

/** Counts of active conversations by goal-fit bucket, for the breakdown bars. */
export interface GoalFitCounts {
  /** on_target */
  good: number;
  /** below_target */
  maybe: number;
  /** off_target */
  low: number;
}

/** Everything the dashboard route needs to render, assembled by the feature query. */
export interface DashboardData {
  /** Incomplete setup steps (profile / AI model / Gmail); empty when all done. */
  setupTasks: SetupTask[];
  needsReply: NeedsReplyItem[];
  /** The top needs-reply conversation + its draft, for the suggested-reply hero. */
  topReply: DashboardTopReply | null;
  /** Active conversations for the Conversations preview list. */
  conversations: DashboardConversation[];
  /** Total open conversations — the "N active threads" count. */
  activeTotal: number;
  /** Goal-fit distribution across the active conversations. */
  goalFit: GoalFitCounts;
  stats: DashboardStats;
  /** Drives the first-sync history-import prompt (shown when connected, not backfilled). */
  gmail: GmailDashboardState;
}
