import type { TimeSaved } from "../../../types/analytics.types";

export interface TimeSavedCardProps {
  /**
   * The backend's per-action weighted time-saved figure (FR-13 / ADR-016):
   * headline `minutesSaved` + `actionsCounted`, the per-action `breakdown`, and
   * the active `baselines` map.
   */
  timeSaved: TimeSaved;
}
