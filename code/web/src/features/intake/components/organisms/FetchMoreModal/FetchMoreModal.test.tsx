import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

// Isolate the trigger logic — the import card does its own data fetching, which the
// modal only mounts once opened; stub it so these tests stay about button vs banner.
vi.mock("../GmailImportCard", () => ({
  GmailImportCard: () => <div data-testid="gmail-import-card" />,
}));

import { FetchMoreModal } from "./FetchMoreModal";

describe("FetchMoreModal", () => {
  it("renders a compact button trigger by default", () => {
    render(<FetchMoreModal mode="first-sync" />);
    expect(screen.getByTestId("fetch-more-button")).toHaveTextContent("Import history");
    expect(screen.queryByTestId("gmail-import-banner")).not.toBeInTheDocument();
  });

  it("renders a prominent warning banner in the banner variant", () => {
    render(<FetchMoreModal mode="first-sync" variant="banner" />);
    expect(screen.getByTestId("gmail-import-banner")).toHaveTextContent(
      "Import your Gmail history",
    );
    expect(screen.getByTestId("gmail-import-banner-cta")).toBeInTheDocument();
    // The compact button is replaced by the banner, not shown alongside it.
    expect(screen.queryByTestId("fetch-more-button")).not.toBeInTheDocument();
  });
});
