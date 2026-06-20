import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Select } from "./Select";

const options = [
  { value: "a", label: "Alpha" },
  { value: "b", label: "Beta" },
];

describe("Select", () => {
  it("shows the placeholder when empty and the option label when set", () => {
    const { rerender } = render(
      <Select value="" onChange={() => {}} options={options} placeholder="All" data-testid="sel" />,
    );
    expect(screen.getByTestId("sel")).toHaveTextContent("All");
    rerender(
      <Select value="b" onChange={() => {}} options={options} placeholder="All" data-testid="sel" />,
    );
    expect(screen.getByTestId("sel")).toHaveTextContent("Beta");
  });

  it("opens the listbox on click and calls onChange when an option is chosen", () => {
    const onChange = vi.fn();
    render(<Select value="" onChange={onChange} options={options} placeholder="All" data-testid="sel" />);

    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("sel"));
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    fireEvent.mouseDown(screen.getByRole("option", { name: "Beta" }));
    expect(onChange).toHaveBeenCalledWith("b");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("opens and selects with the keyboard", () => {
    const onChange = vi.fn();
    render(<Select value="" onChange={onChange} options={options} placeholder="All" data-testid="sel" />);
    const trigger = screen.getByTestId("sel");

    fireEvent.keyDown(trigger, { key: "ArrowDown" }); // opens, active = current ("" at index 0)
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(trigger, { key: "ArrowDown" }); // active -> Alpha
    fireEvent.keyDown(trigger, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("a");
  });
});
