import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn() }),
}));

import type { DashboardTopReply } from "../../../types/dashboard.types";

import { SuggestedReplyHero } from "./SuggestedReplyHero";

const base: DashboardTopReply = {
  conversationId: "conv-1",
  hiringCompany: "Point72",
  roleTitle: "Software Engineer, Enterprise",
  recruiterName: "Marta Jeziak",
  channel: "email",
  draftBody: "Hi Marta, thanks for reaching out about the role — Wednesday works for me.",
};

describe("SuggestedReplyHero", () => {
  it("renders the company, role, recruiter and the draft body", () => {
    render(<SuggestedReplyHero topReply={base} />);
    const hero = screen.getByTestId("suggested-reply-hero");
    expect(hero).toHaveTextContent("Point72");
    expect(hero).toHaveTextContent("Software Engineer, Enterprise");
    expect(hero).toHaveTextContent("Marta Jeziak");
    expect(screen.getByTestId("suggested-reply-body")).toHaveTextContent(/Wednesday works/);
  });

  it("links both actions to the conversation detail route", () => {
    render(<SuggestedReplyHero topReply={base} />);
    expect(screen.getByTestId("suggested-reply-review")).toHaveAttribute(
      "href",
      "/conversations/conv-1",
    );
    expect(screen.getByTestId("suggested-reply-open")).toHaveAttribute(
      "href",
      "/conversations/conv-1",
    );
  });

  it("offers Generate + Open (and no body) when there is no draft yet", () => {
    render(<SuggestedReplyHero topReply={{ ...base, draftBody: null }} />);
    expect(screen.queryByTestId("suggested-reply-body")).not.toBeInTheDocument();
    expect(screen.getByTestId("suggested-reply-empty")).toHaveTextContent(/no draft yet/i);
    expect(screen.getByTestId("generate-draft")).toHaveTextContent(/generate reply/i);
    expect(screen.getByTestId("suggested-reply-open")).toHaveAttribute(
      "href",
      "/conversations/conv-1",
    );
  });

  it("falls back to placeholders when company and recruiter are unknown", () => {
    render(
      <SuggestedReplyHero topReply={{ ...base, hiringCompany: null, recruiterName: null }} />,
    );
    const hero = screen.getByTestId("suggested-reply-hero");
    expect(hero).toHaveTextContent("Unknown company");
    expect(hero).toHaveTextContent(/via email/i);
  });
});
