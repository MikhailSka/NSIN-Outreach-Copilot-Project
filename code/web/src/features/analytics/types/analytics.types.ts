// Domain view-models for the analytics feature (FR-13).
// Mirror the backend `GET /analytics` contract. Field names are camelCase;
// the channel union matches the backend StrEnum values verbatim.

export type AnalyticsChannel = "email" | "linkedin" | "other";

/** Conversation status. Matches the backend StrEnum values verbatim. */
export type ConversationStatus = "open" | "snoozed" | "closed";

/**
 * A value-bearing action logged in `action_event` (FR-13 / ADR-016). The five AI
 * ids (`filter` / `extract` / `research` / `draft` / `ai_edit`) plus the three
 * non-AI value events (`import` / `message_added` / `note_added`). Matches the
 * backend `ActionEventType` StrEnum values verbatim.
 */
export type ActionType =
  | "filter"
  | "extract"
  | "research"
  | "draft"
  | "ai_edit"
  | "import"
  | "message_added"
  | "note_added";

/** One point on the volume-over-time series (a day and its conversation count). */
export interface VolumePoint {
  date: string; // "YYYY-MM-DD"
  count: number;
}

/** One stage of the pipeline funnel and how many conversations reached it. */
export interface FunnelStage {
  stage: string;
  count: number;
}

/** The share of conversations started on a given channel. */
export interface ChannelMixSlice {
  channel: AnalyticsChannel;
  count: number;
}

/** How many conversations are currently in each status (open / snoozed / closed). */
export interface StatusSlice {
  status: ConversationStatus;
  count: number;
}

/**
 * One action's contribution to time-saved: `count × (manualMinutes −
 * assistedMinutes) = minutesSaved` (FR-13 per-action breakdown the chart renders).
 */
export interface ActionBreakdownItem {
  actionType: ActionType;
  count: number;
  manualMinutes: number;
  assistedMinutes: number;
  minutesSaved: number;
}

/**
 * One action's active before/after baseline (manual vs assisted minutes per
 * occurrence). Surfaced so the saved-time claim is auditable on the chart (FR-13).
 */
export interface ActionBaseline {
  actionType: ActionType;
  manualMinutes: number;
  assistedMinutes: number;
}

/** One day's time-saved contribution for the bar chart (FR-13). */
export interface TimeSavedPoint {
  date: string; // "YYYY-MM-DD"
  minutes: number;
}

/**
 * The time-saved figure (FR-13's headline claim) as a PER-ACTION WEIGHTED SUM
 * (ADR-016). `minutesSaved` is `Σ over action_event of baseline.(manual −
 * assisted)` — it tracks work done, not conversation volume. `actionsCounted`
 * is how many action rows contributed. `breakdown` is the per-action count +
 * minutes, and `baselines` is the active editable map, both surfaced so the
 * before/after claim is transparent.
 */
export interface TimeSaved {
  minutesSaved: number;
  actionsCounted: number;
  breakdown: ActionBreakdownItem[];
  baselines: ActionBaseline[];
  byDay: TimeSavedPoint[];
}

/** Response rate stat for the donut chart (FR-13). */
export interface ResponseRate {
  replied: number;
  responded: number;
  percent: number;
}

/** The full analytics read-model for `GET /analytics`. */
export interface Analytics {
  totalConversations: number;
  volumeOverTime: VolumePoint[];
  funnel: FunnelStage[];
  statusDistribution: StatusSlice[];
  channelMix: ChannelMixSlice[];
  timeSaved: TimeSaved;
  responseRate: ResponseRate;
}

/** Optional inclusive date-range filter for the analytics query (YYYY-MM-DD). */
export interface AnalyticsFilters {
  dateFrom?: string;
  dateTo?: string;
}
