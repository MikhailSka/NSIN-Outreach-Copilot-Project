"use client";

import { ChannelMixChart } from "../../molecules/ChannelMixChart";
import { DateRangeFilter } from "../../molecules/DateRangeFilter";
import { FunnelChart } from "../../molecules/FunnelChart";
import { ResponseRateDonut } from "../../molecules/ResponseRateDonut";
import { StatCard } from "../../molecules/StatCard";
import { StatusDistribution } from "../../molecules/StatusDistribution";
import { TimeSavedCard } from "../../molecules/TimeSavedCard";
import { TimeSavedChart } from "../../molecules/TimeSavedChart";
import { VolumeChart } from "../../molecules/VolumeChart";

import type { AnalyticsDashboardProps } from "./AnalyticsDashboard.types";

/**
 * FR-13 analytics dashboard organism. Composes the headline visual row
 * (time-saved bar chart + response-rate donut), the full-width pipeline funnel,
 * three mini stat cards, and secondary charts under a date-range filter.
 * Marked `"use client"` because some child components use browser APIs.
 * Shows a friendly empty state when no conversations have been tracked yet.
 */
export function AnalyticsDashboard({ data }: AnalyticsDashboardProps) {
  const isEmpty = data.totalConversations === 0;

  return (
    <div data-testid="analytics-dashboard" className="space-y-[18px]">
      <DateRangeFilter />

      {isEmpty ? (
        <div
          data-testid="analytics-empty"
          className="glass flex flex-col items-center rounded-[18px] border-dashed border-line-strong p-12 text-center"
        >
          <span
            aria-hidden="true"
            className="flex h-[46px] w-[46px] items-center justify-center rounded-[13px] border border-line bg-accent-soft text-accent"
          >
            <svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 3v18h18" />
              <path d="M7 14l3.5-4 3 2.5L20 6" />
            </svg>
          </span>
          <p className="mt-4 text-[15px] font-bold tracking-[-0.1px] text-fg">No data yet</p>
          <p className="mt-1 text-sm text-muted">
            No data yet — paste a message to start your pipeline.
          </p>
        </div>
      ) : (
        <>
          {/* Row 1: Time-saved bar chart + Response-rate donut */}
          <div className="grid gap-[18px] lg:grid-cols-2">
            <TimeSavedChart
              byDay={data.timeSaved.byDay}
              totalMinutes={data.timeSaved.minutesSaved}
            />
            <ResponseRateDonut responseRate={data.responseRate} />
          </div>

          {/* Row 2: Full-width pipeline funnel */}
          <FunnelChart funnel={data.funnel} />

          {/* Row 3: Mini stat cards */}
          <div data-testid="analytics-stats" className="grid gap-[18px] grid-cols-3">
            <StatCard
              data-testid="stat-total"
              label="Conversations tracked"
              value={data.totalConversations}
              caption="in the selected range"
            />
            <StatCard
              data-testid="stat-processed"
              label="Actions counted"
              value={data.timeSaved.actionsCounted}
              caption="value-bearing actions in range"
            />
            <StatCard
              data-testid="stat-replies"
              label="Replies received"
              value={data.responseRate.responded}
              caption="recruiters who replied"
            />
          </div>

          {/* Row 4: Secondary / "More metrics" section */}
          <div className="space-y-[18px]">
            <h3 className="text-sm font-semibold text-muted uppercase tracking-wide">
              More metrics
            </h3>

            <TimeSavedCard timeSaved={data.timeSaved} />

            <div className="grid gap-[18px] lg:grid-cols-2">
              <StatusDistribution statusDistribution={data.statusDistribution} />
              <ChannelMixChart channelMix={data.channelMix} />
            </div>

            <VolumeChart volumeOverTime={data.volumeOverTime} />
          </div>
        </>
      )}
    </div>
  );
}
