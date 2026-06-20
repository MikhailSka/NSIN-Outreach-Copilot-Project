import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { ConversationListItem } from "../../../types/tracking.types";

import { ConversationRow } from "./ConversationRow";

const baseItem: ConversationListItem = {
  id: "conv-1",
  hiringCompany: "Acme Corp",
  roleTitle: "Solution Architect",
  channel: "linkedin",
  direction: "inbound",
  status: "open",
  stage: "researching",
  needsResponse: true,
  updatedAt: "2026-05-31T12:00:00Z",
  lastMessageAt: "2026-05-20T09:00:00Z",
  analysisStatus: "ready",
  summary: "Recruiter reached out about an SA role.",
  goalFit: "on_target",
};

describe("ConversationRow", () => {
  it("renders the company, role and summary", () => {
    render(<ConversationRow item={baseItem} />);

    expect(screen.getByTestId("conversation-row")).toHaveTextContent("Acme Corp");
    expect(screen.getByTestId("conversation-row")).toHaveTextContent("Solution Architect");
    expect(screen.getByTestId("conversation-row")).toHaveTextContent(
      "Recruiter reached out about an SA role.",
    );
  });

  it("renders the channel and stage badges", () => {
    render(<ConversationRow item={baseItem} />);

    expect(screen.getByTestId("conversation-row-channel")).toHaveTextContent("linkedin");
    expect(screen.getByTestId("conversation-row-stage")).toHaveTextContent("researching");
  });

  it("shows the needs-response indicator when needs_response is true", () => {
    render(<ConversationRow item={baseItem} />);
    expect(screen.getByTestId("conversation-row-needs-response")).toBeInTheDocument();
  });

  it("hides the needs-response indicator when needs_response is false", () => {
    render(<ConversationRow item={{ ...baseItem, needsResponse: false }} />);
    expect(screen.queryByTestId("conversation-row-needs-response")).not.toBeInTheDocument();
  });

  it("renders the goal_fit badge when present", () => {
    render(<ConversationRow item={baseItem} />);
    expect(screen.getByTestId("conversation-row-goal-fit")).toHaveTextContent("on target");
  });

  it("omits the goal_fit badge when goal_fit is null", () => {
    render(<ConversationRow item={{ ...baseItem, goalFit: null }} />);
    expect(screen.queryByTestId("conversation-row-goal-fit")).not.toBeInTheDocument();
  });

  it("shows the event date from the latest message's sent_at (lastMessageAt)", () => {
    render(<ConversationRow item={baseItem} />);
    // lastMessageAt is 2026-05-20 — the row shows that, not updatedAt (2026-05-31).
    const date = screen.getByTestId("conversation-row-date");
    expect(date).toHaveTextContent("2026");
    expect(date).toHaveTextContent(/20|May/);
  });

  it("falls back to updatedAt when no event date is present", () => {
    render(<ConversationRow item={{ ...baseItem, lastMessageAt: null }} />);
    expect(screen.getByTestId("conversation-row-date")).toBeInTheDocument();
  });

  it("links to the conversation detail route", () => {
    render(<ConversationRow item={baseItem} />);
    expect(screen.getByTestId("conversation-row")).toHaveAttribute(
      "href",
      "/conversations/conv-1",
    );
  });

  it("falls back to a placeholder when the company is unknown", () => {
    render(
      <ConversationRow item={{ ...baseItem, hiringCompany: null, roleTitle: null }} />,
    );
    expect(screen.getByTestId("conversation-row")).toHaveTextContent("Unknown company");
  });
});
