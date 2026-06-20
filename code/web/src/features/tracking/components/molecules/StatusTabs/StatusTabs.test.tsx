import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusTabs } from "./StatusTabs";
import { activeStatusTab, statusTabs, tabHref } from "./StatusTabs.logic";

describe("StatusTabs.logic", () => {
  describe("activeStatusTab", () => {
    it("returns 'all' when no status is set", () => {
      expect(activeStatusTab(undefined)).toBe("all");
    });

    it("returns 'open' for the open status", () => {
      expect(activeStatusTab("open")).toBe("open");
    });

    it("returns 'closed' for the closed status", () => {
      expect(activeStatusTab("closed")).toBe("closed");
    });

    it("falls back to 'all' for any other status (e.g. snoozed)", () => {
      expect(activeStatusTab("snoozed")).toBe("all");
    });
  });

  describe("tabHref", () => {
    const all = statusTabs.find((t) => t.key === "all")!;
    const open = statusTabs.find((t) => t.key === "open")!;
    const closed = statusTabs.find((t) => t.key === "closed")!;

    it("sets status=open for the Active tab", () => {
      expect(tabHref("/conversations", {}, open)).toBe("/conversations?status=open");
    });

    it("sets status=closed for the Closed tab", () => {
      expect(tabHref("/conversations", {}, closed)).toBe("/conversations?status=closed");
    });

    it("clears the status param (and yields a bare path) for the All tab", () => {
      expect(tabHref("/conversations", { status: "closed" }, all)).toBe("/conversations");
    });

    it("preserves other active filters while changing status", () => {
      const href = tabHref("/conversations", { stage: "interview", channel: "email" }, closed);
      const params = new URLSearchParams(href.split("?")[1]);
      expect(params.get("stage")).toBe("interview");
      expect(params.get("channel")).toBe("email");
      expect(params.get("status")).toBe("closed");
    });

    it("drops pagination so a tab switch returns to page 1", () => {
      const href = tabHref("/conversations", { page: "4", stage: "offer" }, open);
      const params = new URLSearchParams(href.split("?")[1]);
      expect(params.has("page")).toBe(false);
      expect(params.get("stage")).toBe("offer");
    });

    it("honours a custom basePath", () => {
      expect(tabHref("/pipeline", {}, open)).toBe("/pipeline?status=open");
    });
  });
});

describe("StatusTabs component", () => {
  it("renders all three tabs", () => {
    render(<StatusTabs status={undefined} query={{}} />);
    expect(screen.getByTestId("status-tab-all")).toHaveTextContent("All");
    expect(screen.getByTestId("status-tab-open")).toHaveTextContent("Active");
    expect(screen.getByTestId("status-tab-closed")).toHaveTextContent("Closed");
  });

  it("marks the All tab active when no status is set", () => {
    render(<StatusTabs status={undefined} query={{}} />);
    expect(screen.getByTestId("status-tab-all")).toHaveAttribute("aria-current", "page");
    expect(screen.getByTestId("status-tab-open")).not.toHaveAttribute("aria-current");
    expect(screen.getByTestId("status-tab-closed")).not.toHaveAttribute("aria-current");
  });

  it("marks the Closed tab active when status=closed", () => {
    render(<StatusTabs status="closed" query={{}} />);
    expect(screen.getByTestId("status-tab-closed")).toHaveAttribute("aria-current", "page");
    expect(screen.getByTestId("status-tab-all")).not.toHaveAttribute("aria-current");
  });

  it("builds tab hrefs against /conversations by default, preserving filters", () => {
    render(<StatusTabs status="open" query={{ stage: "interview" }} />);
    expect(screen.getByTestId("status-tab-closed")).toHaveAttribute(
      "href",
      "/conversations?stage=interview&status=closed",
    );
    expect(screen.getByTestId("status-tab-all")).toHaveAttribute(
      "href",
      "/conversations?stage=interview",
    );
  });
});
