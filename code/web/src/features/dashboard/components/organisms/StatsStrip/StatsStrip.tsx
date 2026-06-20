import Link from "next/link";
import type { ReactNode } from "react";

import type { DashboardStats } from "../../../types/dashboard.types";
import { formatHoursFromMinutes } from "../../../lib/stats";

interface StatsStripProps {
  stats: DashboardStats;
}

type TrendTone = "up" | "flat" | "alert";

interface StatCellProps {
  testId: string;
  label: string;
  value: string;
  icon: ReactNode;
  /** The small status line under the number (e.g. "≈ 5.7 h" or "+3 vs last week"). */
  trend?: string;
  trendTone?: TrendTone;
}

const trendTones: Record<TrendTone, string> = {
  up: "text-good",
  flat: "text-muted",
  alert: "text-bad",
};

/** The tiny glyph shown to the left of a trend line, keyed to its tone. */
function TrendIcon({ tone }: { tone: TrendTone }) {
  if (tone === "up") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className="h-[15px] w-[15px]">
        <path d="M3 17l6-6 4 4 8-8" />
        <path d="M17 7h4v4" />
      </svg>
    );
  }
  if (tone === "alert") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className="h-[15px] w-[15px]">
        <circle cx="12" cy="12" r="9" />
        <path d="M12 8v4M12 16h.01" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-[15px] w-[15px]">
      <path d="M5 12h14" />
    </svg>
  );
}

/**
 * One stat as its own 18px glass card (UI-kit `.stat` geometry): 20px padding, a
 * 46px `rounded-[13px]` violet-glass icon tile top-right, the 13px muted label, a
 * ~36px / 700 number with tight tracking, and a small trend line under it.
 */
function StatCell({ testId, label, value, icon, trend, trendTone = "flat" }: StatCellProps) {
  return (
    <div
      data-testid={testId}
      className="glass glass-hover relative overflow-hidden rounded-[18px] p-5 transition-[background-color,box-shadow,transform,border-color] duration-150 hover:-translate-y-[3px]"
    >
      <div className="flex items-center justify-between">
        <span className="flex h-[46px] w-[46px] items-center justify-center rounded-[13px] border border-line bg-accent-soft text-accent [&_svg]:h-[23px] [&_svg]:w-[23px]">
          {icon}
        </span>
      </div>
      <div className="mt-4 text-[13px] font-medium text-muted">{label}</div>
      <div className="mt-0.5 text-[36px] font-bold leading-[1.05] tracking-[-1.2px] text-fg">
        {value}
      </div>
      {trend ? (
        <div
          className={`mt-2 inline-flex items-center gap-1.5 text-[12.5px] font-semibold ${trendTones[trendTone]}`}
        >
          <TrendIcon tone={trendTone} />
          {trend}
        </div>
      ) : null}
    </div>
  );
}

/**
 * The dashboard's four-stat row, linking to analytics: Needs your reply, Active
 * conversations, Reached out this month, and Time saved. Each stat is its own glass
 * card in a responsive grid (2-up on mobile, 4-up from `sm`), matching the UI-kit
 * `.stats` / `.stat` layout.
 */
export function StatsStrip({ stats }: StatsStripProps) {
  return (
    <Link
      href="/analytics"
      data-testid="stats-strip"
      className="group block rounded-[18px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
    >
      <dl className="grid grid-cols-2 gap-[18px] sm:grid-cols-4">
        <StatCell
          testId="stat-needs-reply"
          label="Needs your reply"
          value={String(stats.needsReply)}
          trend={stats.needsReply > 0 ? "Awaiting your reply" : "All caught up"}
          trendTone={stats.needsReply > 0 ? "alert" : "up"}
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
          }
        />
        <StatCell
          testId="stat-active"
          label="Active conversations"
          value={String(stats.activeConversations)}
          trend="In flight"
          trendTone="flat"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
              <path d="M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          }
        />
        <StatCell
          testId="stat-reached-out"
          label="Reached out this month"
          value={String(stats.reachedOutThisMonth)}
          trend="Captured this month"
          trendTone="up"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M22 6l-10 7L2 6" />
              <rect x="2" y="4" width="20" height="16" rx="2" />
            </svg>
          }
        />
        <StatCell
          testId="stat-time-saved"
          label="Time saved"
          value={`${stats.minutesSaved} min`}
          trend={`${formatHoursFromMinutes(stats.minutesSaved)} via AI research & drafts`}
          trendTone="up"
          icon={
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 7v5l3 2" />
            </svg>
          }
        />
      </dl>
    </Link>
  );
}
