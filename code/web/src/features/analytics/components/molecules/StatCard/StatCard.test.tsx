import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatCard } from "./StatCard";

describe("StatCard", () => {
  it("renders the label and value", () => {
    render(<StatCard label="Total conversations" value="4" />);

    const card = screen.getByTestId("stat-card");
    expect(card).toHaveTextContent("Total conversations");
    expect(card).toHaveTextContent("4");
  });

  it("renders an optional caption", () => {
    render(<StatCard label="Conversion rate" value="50%" caption="reached an offer" />);

    expect(screen.getByTestId("stat-card")).toHaveTextContent("reached an offer");
  });

  it("omits the caption block when no caption is given", () => {
    render(<StatCard label="Messages processed" value="12" />);

    expect(screen.queryByTestId("stat-card-caption")).not.toBeInTheDocument();
  });

  it("honours a custom data-testid for distinct cards", () => {
    render(<StatCard label="Conversion rate" value="50%" data-testid="stat-conversion" />);

    expect(screen.getByTestId("stat-conversion")).toHaveTextContent("50%");
  });
});
