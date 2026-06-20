import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Analytics } from "../../../types/analytics.types";

import { AnalyticsDashboard } from "./AnalyticsDashboard";

vi.mock("recharts");

// next/navigation is used by the embedded DateRangeFilter.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/analytics",
}));

const populated: Analytics = {
  totalConversations: 4,
  volumeOverTime: [{ date: "2026-05-31", count: 4 }],
  funnel: [
    { stage: "new", count: 4 },
    { stage: "researching", count: 0 },
    { stage: "replied", count: 2 },
    { stage: "in_conversation", count: 0 },
    { stage: "interview", count: 0 },
    { stage: "offer", count: 0 },
    { stage: "closed", count: 0 },
  ],
  statusDistribution: [
    { status: "open", count: 3 },
    { status: "snoozed", count: 0 },
    { status: "closed", count: 1 },
  ],
  channelMix: [{ channel: "linkedin", count: 4 }],
  timeSaved: {
    minutesSaved: 73,
    actionsCounted: 10,
    breakdown: [
      { actionType: "draft", count: 3, manualMinutes: 15, assistedMinutes: 3, minutesSaved: 36 },
      { actionType: "research", count: 2, manualMinutes: 20, assistedMinutes: 4, minutesSaved: 32 },
      { actionType: "note_added", count: 5, manualMinutes: 2, assistedMinutes: 1, minutesSaved: 5 },
    ],
    baselines: [
      { actionType: "draft", manualMinutes: 15, assistedMinutes: 3 },
      { actionType: "research", manualMinutes: 20, assistedMinutes: 4 },
      { actionType: "note_added", manualMinutes: 2, assistedMinutes: 1 },
    ],
    byDay: [
      { date: "2026-05-01", minutes: 102 },
      { date: "2026-05-02", minutes: 78 },
    ],
  },
  responseRate: { replied: 4, responded: 3, percent: 75 },
};

const empty: Analytics = {
  totalConversations: 0,
  volumeOverTime: [],
  funnel: [
    { stage: "new", count: 0 },
    { stage: "researching", count: 0 },
    { stage: "replied", count: 0 },
    { stage: "in_conversation", count: 0 },
    { stage: "interview", count: 0 },
    { stage: "offer", count: 0 },
    { stage: "closed", count: 0 },
  ],
  statusDistribution: [
    { status: "open", count: 0 },
    { status: "snoozed", count: 0 },
    { status: "closed", count: 0 },
  ],
  channelMix: [],
  timeSaved: { minutesSaved: 0, actionsCounted: 0, breakdown: [], baselines: [], byDay: [] },
  responseRate: { replied: 0, responded: 0, percent: 0 },
};

describe("AnalyticsDashboard", () => {
  describe("empty state", () => {
    it("shows the guidance message when there are no conversations", () => {
      render(<AnalyticsDashboard data={empty} />);

      const emptyState = screen.getByTestId("analytics-empty");
      expect(emptyState).toBeInTheDocument();
      expect(emptyState).toHaveTextContent(/no data yet/i);
      expect(emptyState).toHaveTextContent(/paste a message/i);
    });

    it("does not render the stat cards or charts when empty", () => {
      render(<AnalyticsDashboard data={empty} />);

      expect(screen.queryByTestId("analytics-stats")).not.toBeInTheDocument();
      expect(screen.queryByTestId("analytics-funnel")).not.toBeInTheDocument();
      expect(screen.queryByTestId("analytics-time-saved")).not.toBeInTheDocument();
    });

    it("still renders the date range filter so the user can widen the window", () => {
      render(<AnalyticsDashboard data={empty} />);

      expect(screen.getByTestId("analytics-date-from")).toBeInTheDocument();
    });
  });

  describe("populated", () => {
    it("renders the headline stat cards (total + actions counted)", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.getByTestId("stat-total")).toHaveTextContent("4");
      expect(screen.getByTestId("stat-processed")).toHaveTextContent("10");
    });

    it("does NOT render a conversion-rate stat card (backend removed it)", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.queryByTestId("stat-conversion")).not.toBeInTheDocument();
      expect(screen.queryByText(/conversion rate/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
    });

    it("renders a status-distribution panel with open, snoozed and closed counts", () => {
      render(<AnalyticsDashboard data={populated} />);

      const panel = screen.getByTestId("analytics-status-distribution");
      expect(panel).toBeInTheDocument();
      expect(panel).toHaveTextContent(/open/i);
      expect(panel).toHaveTextContent(/snoozed/i);
      expect(panel).toHaveTextContent(/closed/i);
    });

    it("renders the time-saved centerpiece with the weighted figure", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.getByTestId("analytics-time-saved")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-hours")).toHaveTextContent("≈ 1.2 h");
    });

    it("renders the per-action breakdown and the baseline map in the time-saved card", () => {
      render(<AnalyticsDashboard data={populated} />);

      // One breakdown row per returned action_type, human-labeled.
      expect(screen.getByTestId("time-saved-row-draft-label")).toHaveTextContent("Reply draft");
      expect(screen.getByTestId("time-saved-row-research")).toBeInTheDocument();
      expect(screen.getByTestId("time-saved-row-note_added")).toBeInTheDocument();
      // The active baseline map is visible for transparency.
      expect(screen.getByTestId("time-saved-baseline")).toHaveTextContent(
        /how this is calculated/i,
      );
      expect(screen.getByTestId("time-saved-baseline-draft-manual")).toHaveTextContent("15 min");
    });

    it("renders the funnel, channel-mix and volume charts", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.getByTestId("analytics-funnel")).toBeInTheDocument();
      expect(screen.getByTestId("analytics-channel-mix")).toBeInTheDocument();
      expect(screen.getByTestId("analytics-volume")).toBeInTheDocument();
    });

    it("does not show the empty state when there is data", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.queryByTestId("analytics-empty")).not.toBeInTheDocument();
    });

    it("renders the response-rate donut", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.getByTestId("analytics-response-rate")).toBeInTheDocument();
    });

    it("renders the time-saved bar chart", () => {
      render(<AnalyticsDashboard data={populated} />);

      expect(screen.getByTestId("analytics-time-saved-chart")).toBeInTheDocument();
    });
  });
});
