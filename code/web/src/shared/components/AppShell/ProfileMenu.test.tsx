import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ push: vi.fn() }),
}));

import { ProfileMenu } from "./ProfileMenu";

describe("ProfileMenu", () => {
  it("opens the menu with the Setup and Settings links", () => {
    render(<ProfileMenu />);
    expect(screen.queryByTestId("profile-menu")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("profile-menu-trigger"));
    expect(screen.getByTestId("profile-menu")).toBeInTheDocument();
    expect(screen.getByTestId("profile-menu-setup")).toHaveAttribute("href", "/setup");
    expect(screen.getByTestId("profile-menu-settings")).toHaveAttribute("href", "/settings");
  });
});
