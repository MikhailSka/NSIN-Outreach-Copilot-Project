import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/conversations",
}));

import { FilterControls } from "./FilterControls";

beforeEach(() => {
  mocks.push.mockClear();
  mocks.replace.mockClear();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("FilterControls", () => {
  it("renders the tabs slot and keeps the filter panel collapsed until toggled", () => {
    render(<FilterControls tabs={<nav data-testid="tabs-slot">tabs</nav>} />);
    expect(screen.getByTestId("tabs-slot")).toBeInTheDocument();
    expect(screen.queryByTestId("filter-panel")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("filters-toggle"));
    expect(screen.getByTestId("filter-panel")).toBeInTheDocument();
  });

  it("rewrites the URL when a stage option is chosen", () => {
    render(<FilterControls tabs={null} />);
    fireEvent.click(screen.getByTestId("filters-toggle"));
    fireEvent.click(screen.getByTestId("filter-stage"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Interview" }));
    expect(mocks.push).toHaveBeenCalledWith("/conversations?stage=interview");
  });

  it("toggles needs_response through the checkbox", () => {
    render(<FilterControls tabs={null} />);
    fireEvent.click(screen.getByTestId("filters-toggle"));
    fireEvent.click(screen.getByTestId("filter-needs-response"));
    expect(mocks.push).toHaveBeenCalledWith("/conversations?needs_response=true");
  });

  it("debounces the company search and replaces (not pushes) the URL", () => {
    vi.useFakeTimers();
    render(<FilterControls tabs={null} />);

    fireEvent.change(screen.getByTestId("filter-company"), { target: { value: "Acme" } });
    expect(mocks.replace).not.toHaveBeenCalled();

    vi.advanceTimersByTime(450);
    expect(mocks.replace).toHaveBeenCalledWith("/conversations?company=Acme");
    expect(mocks.push).not.toHaveBeenCalled();
  });
});
