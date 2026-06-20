import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { StatusSlice } from "../../../types/analytics.types";

import { StatusDistribution } from "./StatusDistribution";

const distribution: StatusSlice[] = [
  { status: "open", count: 12 },
  { status: "snoozed", count: 3 },
  { status: "closed", count: 1 },
];

describe("StatusDistribution", () => {
  it("renders a labeled row for each status with its count", () => {
    render(<StatusDistribution statusDistribution={distribution} />);

    const open = screen.getByTestId("status-row-open");
    expect(open).toHaveTextContent(/open/i);
    expect(within(open).getByTestId("status-count-open")).toHaveTextContent("12");

    const snoozed = screen.getByTestId("status-row-snoozed");
    expect(snoozed).toHaveTextContent(/snoozed/i);
    expect(within(snoozed).getByTestId("status-count-snoozed")).toHaveTextContent("3");

    const closed = screen.getByTestId("status-row-closed");
    expect(closed).toHaveTextContent(/closed/i);
    expect(within(closed).getByTestId("status-count-closed")).toHaveTextContent("1");
  });

  it("has a heading naming the panel", () => {
    render(<StatusDistribution statusDistribution={distribution} />);
    expect(screen.getByTestId("analytics-status-distribution")).toHaveTextContent(/status distribution/i);
  });

  it("renders zero counts without producing NaN", () => {
    render(
      <StatusDistribution
        statusDistribution={[
          { status: "open", count: 0 },
          { status: "snoozed", count: 0 },
          { status: "closed", count: 0 },
        ]}
      />,
    );

    expect(screen.getByTestId("status-count-open")).toHaveTextContent("0");
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
  });
});
