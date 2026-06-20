import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { DashboardStats } from "../../../types/dashboard.types";

import { StatsStrip } from "./StatsStrip";

const stats: DashboardStats = {
  needsReply: 12,
  activeConversations: 16,
  reachedOutThisMonth: 10,
  minutesSaved: 1360,
};

describe("StatsStrip", () => {
  it("renders the four headline stats with their values", () => {
    render(<StatsStrip stats={stats} />);

    expect(screen.getByTestId("stat-needs-reply")).toHaveTextContent("12");
    expect(screen.getByTestId("stat-active")).toHaveTextContent("16");
    expect(screen.getByTestId("stat-reached-out")).toHaveTextContent("10");
    expect(screen.getByTestId("stat-time-saved")).toHaveTextContent("1360");
  });

  it("shows the time saved in hours as well as minutes", () => {
    render(<StatsStrip stats={stats} />);
    // 1360 minutes ≈ 22.7 h
    expect(screen.getByTestId("stat-time-saved")).toHaveTextContent("22.7");
  });

  it("links the strip to the analytics page", () => {
    render(<StatsStrip stats={stats} />);
    expect(screen.getByTestId("stats-strip")).toHaveAttribute("href", "/analytics");
  });
});
