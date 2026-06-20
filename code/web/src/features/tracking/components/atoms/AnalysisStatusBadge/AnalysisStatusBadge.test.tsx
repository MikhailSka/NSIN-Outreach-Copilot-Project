import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AnalysisStatusBadge } from "./AnalysisStatusBadge";

describe("AnalysisStatusBadge", () => {
  it("renders an Analyzing badge while a background pass runs", () => {
    render(<AnalysisStatusBadge status="analyzing" />);
    expect(screen.getByTestId("analysis-status-badge")).toHaveTextContent(/Analyzing/i);
  });

  it("renders a failed re-run hint when analysis failed", () => {
    render(<AnalysisStatusBadge status="failed" />);
    expect(screen.getByTestId("analysis-status-badge")).toHaveTextContent(
      /Analysis failed/i,
    );
  });

  it("renders nothing when ready (the artefacts speak instead)", () => {
    const { container } = render(<AnalysisStatusBadge status="ready" />);
    expect(screen.queryByTestId("analysis-status-badge")).not.toBeInTheDocument();
    expect(container).toBeEmptyDOMElement();
  });

  it("honours a custom data-testid", () => {
    render(
      <AnalysisStatusBadge status="analyzing" data-testid="row-analysis-status" />,
    );
    expect(screen.getByTestId("row-analysis-status")).toBeInTheDocument();
  });
});
