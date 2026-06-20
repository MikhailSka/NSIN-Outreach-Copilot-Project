import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
}));

import { PageActions } from "./PageActions";

describe("PageActions", () => {
  it("shows only New message when Gmail is not connected", () => {
    render(<PageActions gmailConnected={false} gmailBackfilled={false} />);
    expect(screen.getByTestId("new-message-button")).toBeInTheDocument();
    expect(screen.queryByTestId("fetch-more-button")).not.toBeInTheDocument();
    expect(screen.queryByTestId("gmail-sync")).not.toBeInTheDocument();
  });

  it("does not put Import or Sync in the header before backfill (the banner handles import)", () => {
    render(<PageActions gmailConnected gmailBackfilled={false} />);
    // The first-sync "Import history" is now a prominent banner, not a header button, so
    // PageActions shows only New message until history has been backfilled.
    expect(screen.getByTestId("new-message-button")).toBeInTheDocument();
    expect(screen.queryByTestId("fetch-more-button")).not.toBeInTheDocument();
    expect(screen.queryByTestId("gmail-sync")).not.toBeInTheDocument();
  });

  it("offers Fetch more + Sync once connected and backfilled", () => {
    render(<PageActions gmailConnected gmailBackfilled />);
    expect(screen.getByTestId("fetch-more-button")).toHaveTextContent("Fetch more");
    expect(screen.getByTestId("gmail-sync")).toBeInTheDocument();
  });
});
