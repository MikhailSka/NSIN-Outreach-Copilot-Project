import type { StatusSlice } from "../../../types/analytics.types";

export interface StatusDistributionProps {
  /** Conversation count per status (open / snoozed / closed). */
  statusDistribution: StatusSlice[];
}
