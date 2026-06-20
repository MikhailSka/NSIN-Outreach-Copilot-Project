import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { GoalFitBreakdown } from "./GoalFitBreakdown";

describe("GoalFitBreakdown", () => {
  it("renders the three fit buckets with their counts", () => {
    render(<GoalFitBreakdown counts={{ good: 4, maybe: 3, low: 1 }} />);
    expect(screen.getByTestId("goal-fit-good")).toHaveTextContent("Good fit");
    expect(screen.getByTestId("goal-fit-good")).toHaveTextContent("4");
    expect(screen.getByTestId("goal-fit-maybe")).toHaveTextContent("3");
    expect(screen.getByTestId("goal-fit-low")).toHaveTextContent("1");
  });
});
