import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ProgressBar } from "./ProgressBar";

describe("ProgressBar", () => {
  it("renders a determinate bar with the width and aria values", () => {
    render(<ProgressBar value={42} label="Downloading" />);
    const bar = screen.getByRole("progressbar", { name: "Downloading" });
    expect(bar).toHaveAttribute("aria-valuenow", "42");
    expect(bar).toHaveAttribute("aria-valuemin", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "100");
    // The fill element carries the width style.
    const fill = bar.firstElementChild as HTMLElement;
    expect(fill).toHaveStyle({ width: "42%" });
  });

  it("clamps an out-of-range value into 0–100", () => {
    render(<ProgressBar value={140} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "100");
    const fill = bar.firstElementChild as HTMLElement;
    expect(fill).toHaveStyle({ width: "100%" });
  });

  it("renders an indeterminate bar with no aria-valuenow when value is null", () => {
    render(<ProgressBar value={null} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).not.toHaveAttribute("aria-valuenow");
    expect(bar).not.toHaveAttribute("aria-valuemax");
  });
});
