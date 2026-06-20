import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Checkbox } from "./Checkbox";

describe("Checkbox", () => {
  it("renders its label and reflects the checked state", () => {
    render(<Checkbox checked readOnly label="Needs a response" data-testid="cb" />);
    expect(screen.getByText("Needs a response")).toBeInTheDocument();
    expect(screen.getByTestId("cb")).toBeChecked();
  });

  it("fires onChange when toggled", () => {
    const onChange = vi.fn();
    render(<Checkbox checked={false} onChange={onChange} data-testid="cb" />);
    fireEvent.click(screen.getByTestId("cb"));
    expect(onChange).toHaveBeenCalled();
  });
});
