import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ResponseRateDonut } from "./ResponseRateDonut";

describe("ResponseRateDonut", () => {
  it("renders the donut container", () => {
    render(<ResponseRateDonut responseRate={{ replied: 4, responded: 3, percent: 75 }} />);
    expect(screen.getByTestId("analytics-response-rate")).toBeInTheDocument();
  });

  it("shows the percent value", () => {
    render(<ResponseRateDonut responseRate={{ replied: 4, responded: 3, percent: 75 }} />);
    expect(screen.getByTestId("response-rate-percent")).toHaveTextContent("75%");
  });

  it("shows an empty hint when there are no replies yet", () => {
    render(<ResponseRateDonut responseRate={{ replied: 0, responded: 0, percent: 0 }} />);
    expect(screen.getByTestId("response-rate-no-data")).toBeInTheDocument();
  });
});
