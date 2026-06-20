import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { DashboardConversation } from "../../../types/dashboard.types";

import { ConversationsPreview } from "./ConversationsPreview";

const base: DashboardConversation = {
  id: "c1",
  hiringCompany: "Point72",
  roleTitle: "Engineer",
  channel: "email",
  stage: "new",
  status: "open",
  needsResponse: true,
  goalFit: "on_target",
  summary: null,
  date: "2026-06-18T12:00:00Z",
};

const items: DashboardConversation[] = [
  base,
  { ...base, id: "c2", hiringCompany: "Acme", needsResponse: false, goalFit: "off_target" },
  { ...base, id: "c3", hiringCompany: "Globex", needsResponse: false, goalFit: "below_target" },
];

describe("ConversationsPreview", () => {
  it("renders the active count and one row per conversation, linking to detail", () => {
    render(<ConversationsPreview conversations={items} activeTotal={8} />);
    expect(screen.getByTestId("dashboard-conversations")).toHaveTextContent("8 active threads");
    const rows = screen.getAllByTestId("dashboard-conv-row");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveAttribute("href", "/conversations/c1");
  });

  it("filters to needs-reply and good-fit via the segmented control", () => {
    render(<ConversationsPreview conversations={items} activeTotal={8} />);

    fireEvent.click(screen.getByTestId("dashboard-conv-filter-needs"));
    expect(screen.getAllByTestId("dashboard-conv-row")).toHaveLength(1);

    fireEvent.click(screen.getByTestId("dashboard-conv-filter-good"));
    expect(screen.getAllByTestId("dashboard-conv-row")).toHaveLength(1);

    fireEvent.click(screen.getByTestId("dashboard-conv-filter-all"));
    expect(screen.getAllByTestId("dashboard-conv-row")).toHaveLength(3);
  });
});
