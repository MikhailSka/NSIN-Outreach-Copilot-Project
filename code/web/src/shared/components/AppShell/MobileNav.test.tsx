import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

import { MobileNav } from "./MobileNav";

describe("MobileNav", () => {
  it("opens a drawer holding every destination", () => {
    render(<MobileNav />);
    expect(screen.queryByTestId("mobile-nav")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("mobile-nav-trigger"));
    const drawer = screen.getByTestId("mobile-nav");
    for (const label of ["Dashboard", "Conversations", "Analytics", "Setup", "Settings"]) {
      expect(within(drawer).getByText(label)).toBeInTheDocument();
    }
  });

  it("closes the drawer when the backdrop is clicked", () => {
    render(<MobileNav />);
    fireEvent.click(screen.getByTestId("mobile-nav-trigger"));
    fireEvent.click(screen.getByTestId("mobile-nav-backdrop"));
    expect(screen.queryByTestId("mobile-nav")).not.toBeInTheDocument();
  });
});
