import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TimeSavedChart } from "./TimeSavedChart";

const byDay = [
  { date: "2026-05-01", minutes: 102 },
  { date: "2026-05-02", minutes: 78 },
  { date: "2026-05-03", minutes: 0 },
];

describe("TimeSavedChart", () => {
  it("renders the chart container", () => {
    render(<TimeSavedChart byDay={byDay} totalMinutes={180} />);
    expect(screen.getByTestId("analytics-time-saved-chart")).toBeInTheDocument();
  });

  it("renders a bar for each day", () => {
    render(<TimeSavedChart byDay={byDay} totalMinutes={180} />);
    // 3 bars rendered
    const bars = screen.getAllByTestId(/^time-saved-bar-/);
    expect(bars).toHaveLength(3);
  });

  it("shows empty state when byDay is empty", () => {
    render(<TimeSavedChart byDay={[]} totalMinutes={0} />);
    expect(screen.getByTestId("analytics-time-saved-chart")).toBeInTheDocument();
    expect(screen.getByText(/no daily data/i)).toBeInTheDocument();
  });
});
