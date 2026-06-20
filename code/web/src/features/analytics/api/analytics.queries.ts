import { apiUrl } from "@/shared/lib/api";

import type {
  ActionBaseline,
  ActionBreakdownItem,
  ActionType,
  Analytics,
  AnalyticsChannel,
  ChannelMixSlice,
  ConversationStatus,
  FunnelStage,
  ResponseRate,
  StatusSlice,
  TimeSaved,
  TimeSavedPoint,
  VolumePoint,
} from "../types/analytics.types";

// --- Backend DTO (snake_case) --------------------------------------------------

interface VolumePointDto {
  date: string;
  count: number;
}

interface FunnelStageDto {
  stage: string;
  count: number;
}

interface ChannelMixSliceDto {
  channel: AnalyticsChannel;
  count: number;
}

interface StatusSliceDto {
  status: ConversationStatus;
  count: number;
}

interface ActionBreakdownItemDto {
  action_type: ActionType;
  count: number;
  manual_minutes: number;
  assisted_minutes: number;
  minutes_saved: number;
}

interface ActionBaselineDto {
  action_type: ActionType;
  manual_minutes: number;
  assisted_minutes: number;
}

interface TimeSavedPointDto {
  date: string;
  minutes: number;
}

interface TimeSavedDto {
  minutes_saved: number;
  actions_counted: number;
  breakdown: ActionBreakdownItemDto[];
  baselines: ActionBaselineDto[];
  by_day: TimeSavedPointDto[];
}

interface ResponseRateDto {
  replied: number;
  responded: number;
  percent: number;
}

interface AnalyticsDto {
  total_conversations: number;
  volume_over_time: VolumePointDto[];
  funnel: FunnelStageDto[];
  status_distribution: StatusSliceDto[];
  channel_mix: ChannelMixSliceDto[];
  time_saved: TimeSavedDto;
  response_rate: ResponseRateDto;
}

// --- Mappers -------------------------------------------------------------------

function mapVolume(dto: VolumePointDto): VolumePoint {
  return { date: dto.date, count: dto.count };
}

function mapFunnel(dto: FunnelStageDto): FunnelStage {
  return { stage: dto.stage, count: dto.count };
}

function mapChannel(dto: ChannelMixSliceDto): ChannelMixSlice {
  return { channel: dto.channel, count: dto.count };
}

function mapStatus(dto: StatusSliceDto): StatusSlice {
  return { status: dto.status, count: dto.count };
}

function mapBreakdownItem(dto: ActionBreakdownItemDto): ActionBreakdownItem {
  return {
    actionType: dto.action_type,
    count: dto.count,
    manualMinutes: dto.manual_minutes,
    assistedMinutes: dto.assisted_minutes,
    minutesSaved: dto.minutes_saved,
  };
}

function mapBaseline(dto: ActionBaselineDto): ActionBaseline {
  return {
    actionType: dto.action_type,
    manualMinutes: dto.manual_minutes,
    assistedMinutes: dto.assisted_minutes,
  };
}

function mapTimeSavedPoint(dto: TimeSavedPointDto): TimeSavedPoint {
  return { date: dto.date, minutes: dto.minutes };
}

function mapTimeSaved(dto: TimeSavedDto): TimeSaved {
  return {
    minutesSaved: dto.minutes_saved,
    actionsCounted: dto.actions_counted,
    breakdown: (dto.breakdown ?? []).map(mapBreakdownItem),
    baselines: (dto.baselines ?? []).map(mapBaseline),
    byDay: (dto.by_day ?? []).map(mapTimeSavedPoint),
  };
}

function mapResponseRate(dto: ResponseRateDto | undefined): ResponseRate {
  return {
    replied: dto?.replied ?? 0,
    responded: dto?.responded ?? 0,
    percent: dto?.percent ?? 0,
  };
}

// --- Querystring ---------------------------------------------------------------

/** Build the optional `date_from` / `date_to` query string, dropping blanks. */
function toQueryString(dateFrom?: string, dateTo?: string): string {
  const params = new URLSearchParams();
  if (dateFrom && dateFrom.trim().length > 0) params.set("date_from", dateFrom.trim());
  if (dateTo && dateTo.trim().length > 0) params.set("date_to", dateTo.trim());
  const qs = params.toString();
  return qs.length > 0 ? `?${qs}` : "";
}

// --- Public fetcher ------------------------------------------------------------

/**
 * Server-side read of the FR-13 analytics snapshot. Both dates are optional and
 * inclusive (YYYY-MM-DD). Always fetched fresh (`no-store`) so the dashboard
 * reflects the current pipeline.
 */
export async function getAnalytics(
  dateFrom?: string,
  dateTo?: string,
): Promise<Analytics> {
  const res = await fetch(apiUrl(`/analytics${toQueryString(dateFrom, dateTo)}`), {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load analytics (${res.status})`);
  }
  const dto = (await res.json()) as AnalyticsDto;
  return {
    totalConversations: dto.total_conversations,
    volumeOverTime: dto.volume_over_time.map(mapVolume),
    funnel: dto.funnel.map(mapFunnel),
    statusDistribution: dto.status_distribution.map(mapStatus),
    channelMix: dto.channel_mix.map(mapChannel),
    timeSaved: mapTimeSaved(dto.time_saved),
    responseRate: mapResponseRate(dto.response_rate),
  };
}
