import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { pasteMessage } from "../../../api/intake.actions";

import { NewConversationModal } from "./NewConversationModal";

vi.mock("../../../api/intake.actions", () => ({
  pasteMessage: vi.fn(),
}));

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

const mockedPasteMessage = vi.mocked(pasteMessage);

describe("NewConversationModal", () => {
  beforeEach(() => {
    push.mockReset();
    mockedPasteMessage.mockReset();
    mockedPasteMessage.mockResolvedValue({ ok: true, conversationId: "conv-123" });
  });

  it("renders the paste form when open", () => {
    render(<NewConversationModal open onClose={vi.fn()} />);
    expect(screen.getByTestId("new-conversation-modal")).toBeInTheDocument();
    expect(screen.getByTestId("paste-body")).toBeInTheDocument();
    expect(screen.getByTestId("paste-source")).toBeInTheDocument();
  });

  it("renders nothing when closed", () => {
    render(<NewConversationModal open={false} onClose={vi.fn()} />);
    expect(screen.queryByTestId("new-conversation-modal")).not.toBeInTheDocument();
  });

  it("blocks submission while the body is empty", async () => {
    const user = userEvent.setup();
    render(<NewConversationModal open onClose={vi.fn()} />);

    expect(screen.getByTestId("paste-submit")).toBeDisabled();
    await user.type(screen.getByTestId("paste-body"), "   ");
    expect(screen.getByTestId("paste-submit")).toBeDisabled();
    expect(mockedPasteMessage).not.toHaveBeenCalled();
  });

  it("calls pasteMessage with the entered body and selected source", async () => {
    const user = userEvent.setup();
    render(<NewConversationModal open onClose={vi.fn()} />);

    await user.type(screen.getByTestId("paste-body"), "Hi, we have a role for you");
    fireEvent.click(screen.getByTestId("paste-source"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Email" }));
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(mockedPasteMessage).toHaveBeenCalledTimes(1));
    const arg = mockedPasteMessage.mock.calls[0][0];
    expect(arg.body).toBe("Hi, we have a role for you");
    expect(arg.source).toBe("email");
  });

  it("navigates to the conversation detail route on success", async () => {
    const user = userEvent.setup();
    render(<NewConversationModal open onClose={vi.fn()} />);

    await user.type(screen.getByTestId("paste-body"), "A pasted message");
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/conversations/conv-123"));
  });

  it("shows an error message and does not navigate when the action fails", async () => {
    mockedPasteMessage.mockResolvedValue({
      ok: false,
      error: "Could not save the message (500).",
    });
    const user = userEvent.setup();
    render(<NewConversationModal open onClose={vi.fn()} />);

    await user.type(screen.getByTestId("paste-body"), "A pasted message");
    await user.click(screen.getByTestId("paste-submit"));

    expect(await screen.findByTestId("paste-error")).toHaveTextContent("Could not save");
    expect(push).not.toHaveBeenCalled();
  });

  it("calls onClose on Escape", () => {
    const onClose = vi.fn();
    render(<NewConversationModal open onClose={onClose} />);
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("calls onClose when the backdrop is clicked", () => {
    const onClose = vi.fn();
    render(<NewConversationModal open onClose={onClose} />);
    fireEvent.click(screen.getByTestId("modal-backdrop"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
