import type { ChannelMixSlice } from "../../../types/analytics.types";

export interface ChannelMixChartProps {
  /** The conversation count per origin channel. */
  channelMix: ChannelMixSlice[];
}
