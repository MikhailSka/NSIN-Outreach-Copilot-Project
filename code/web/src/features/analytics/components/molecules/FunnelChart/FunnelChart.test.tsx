import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FunnelChart } from "./FunnelChart";

const funnel = [
  { stage: "new", count: 10 },
  { stage: "researching", count: 6 },
  { stage: "replied", count: 4 },
  { stage: "in_conversation", count: 2 },
  { stage: "interview", count: 1 },
  { stage: "offer", count: 0 },
  { stage: "closed", count: 1 },
];

describe("FunnelChart", () => {
  it("renders the funnel container", () => {
    render(<FunnelChart funnel={funnel} />);
    expect(screen.getByTestId("analytics-funnel")).toBeInTheDocument();
  });

  it("renders a row for each stage", () => {
    render(<FunnelChart funnel={funnel} />);
    expect(screen.getByTestId("funnel-row-new")).toBeInTheDocument();
    expect(screen.getByTestId("funnel-row-interview")).toBeInTheDocument();
  });

  it("displays stage labels in humanized form", () => {
    render(<FunnelChart funnel={funnel} />);
    expect(screen.getByTestId("analytics-funnel")).toHaveTextContent("In conversation");
  });

  it("shows empty state when all counts are 0", () => {
    const emptyFunnel = funnel.map((s) => ({ ...s, count: 0 }));
    render(<FunnelChart funnel={emptyFunnel} />);
    expect(screen.getByText(/no pipeline data/i)).toBeInTheDocument();
  });
});
