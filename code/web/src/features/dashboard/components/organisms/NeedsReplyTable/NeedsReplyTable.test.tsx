import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { NeedsReplyItem } from "../../../types/dashboard.types";

import { NeedsReplyTable } from "./NeedsReplyTable";

// The table composes the intake NewConversationButton, whose modal calls
// useRouter() during render. Stub next/navigation so the organism renders.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

const rows: NeedsReplyItem[] = [
  {
    id: "conv-1",
    hiringCompany: "Acme Corp",
    roleTitle: "Solution Architect",
    channel: "linkedin",
    recruiterName: "Jane Recruiter",
    stage: "researching",
    updatedAt: "2026-05-31T12:00:00Z",
  },
  {
    id: "conv-2",
    hiringCompany: null,
    roleTitle: null,
    channel: "email",
    recruiterName: null,
    stage: "new",
    updatedAt: "2026-05-30T09:30:00Z",
  },
];

describe("NeedsReplyTable", () => {
  it("renders one row per item, each linking to the conversation detail route", () => {
    render(<NeedsReplyTable items={rows} />);

    const renderedRows = screen.getAllByTestId("needs-reply-row");
    expect(renderedRows).toHaveLength(2);
    expect(renderedRows[0]).toHaveTextContent("Acme Corp");
    expect(renderedRows[0]).toHaveTextContent("Solution Architect");
    expect(renderedRows[0]).toHaveAttribute("href", "/conversations/conv-1");
    expect(renderedRows[1]).toHaveAttribute("href", "/conversations/conv-2");
  });

  it("shows the recruiter name when present and falls back to the channel otherwise", () => {
    render(<NeedsReplyTable items={rows} />);
    const renderedRows = screen.getAllByTestId("needs-reply-row");
    expect(renderedRows[0]).toHaveTextContent("Jane Recruiter");
    expect(renderedRows[1]).toHaveTextContent("email");
  });

  it("falls back to a placeholder company when unknown", () => {
    render(<NeedsReplyTable items={rows} />);
    const renderedRows = screen.getAllByTestId("needs-reply-row");
    expect(renderedRows[1]).toHaveTextContent("Unknown company");
  });

  it("renders the New message button and the See all conversations link", () => {
    render(<NeedsReplyTable items={rows} />);
    expect(screen.getByTestId("new-message-button")).toBeInTheDocument();
    const seeAll = screen.getByTestId("see-all-conversations");
    expect(seeAll).toHaveAttribute("href", "/conversations");
  });

  it("shows the all-caught-up empty state and no table when there are no items", () => {
    render(<NeedsReplyTable items={[]} />);
    expect(screen.queryByTestId("needs-reply-row")).not.toBeInTheDocument();
    expect(screen.getByTestId("needs-reply-empty")).toHaveTextContent(
      /all caught up/i,
    );
    // The New message entry point is still available in the empty state.
    expect(screen.getByTestId("new-message-button")).toBeInTheDocument();
  });
});
