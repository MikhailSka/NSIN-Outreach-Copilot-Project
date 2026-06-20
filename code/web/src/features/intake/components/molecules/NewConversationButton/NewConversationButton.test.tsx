import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NewConversationButton } from "./NewConversationButton";

vi.mock("../../../api/intake.actions", () => ({
  pasteMessage: vi.fn().mockResolvedValue({ ok: true, conversationId: "c1" }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("NewConversationButton", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the trigger button and keeps the modal closed initially", () => {
    render(<NewConversationButton />);
    expect(screen.getByTestId("new-message-button")).toBeInTheDocument();
    expect(screen.queryByTestId("new-conversation-modal")).not.toBeInTheDocument();
  });

  it("opens the modal when the button is clicked", async () => {
    const user = userEvent.setup();
    render(<NewConversationButton />);

    await user.click(screen.getByTestId("new-message-button"));
    expect(screen.getByTestId("new-conversation-modal")).toBeInTheDocument();
  });

  it("closes the modal on Escape", async () => {
    const user = userEvent.setup();
    render(<NewConversationButton />);

    await user.click(screen.getByTestId("new-message-button"));
    expect(screen.getByTestId("new-conversation-modal")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("new-conversation-modal")).not.toBeInTheDocument();
  });

  it("accepts a custom label", () => {
    render(<NewConversationButton label="Add message" />);
    expect(screen.getByTestId("new-message-button")).toHaveTextContent("Add message");
  });
});
