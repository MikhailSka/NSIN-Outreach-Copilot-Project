import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { deleteConversation } from "../../../api/tracking.actions";

import { DeleteConversation } from "./DeleteConversation";

vi.mock("../../../api/tracking.actions", () => ({
  deleteConversation: vi.fn(),
}));

const { refreshSpy, pushSpy } = vi.hoisted(() => ({
  refreshSpy: vi.fn(),
  pushSpy: vi.fn(),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshSpy, push: pushSpy }),
}));

const mockedDelete = vi.mocked(deleteConversation);

describe("DeleteConversation", () => {
  beforeEach(() => {
    mockedDelete.mockReset();
    refreshSpy.mockReset();
    pushSpy.mockReset();
    mockedDelete.mockResolvedValue({ ok: true });
  });

  it("does not show the confirm dialog until the delete button is clicked", () => {
    render(<DeleteConversation conversationId="conv-1" />);
    expect(screen.queryByTestId("delete-conversation-dialog")).not.toBeInTheDocument();
  });

  it("opens a confirm dialog with the irreversible-delete warning", async () => {
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));

    const dialog = screen.getByTestId("delete-conversation-dialog");
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveTextContent("This permanently deletes the conversation and its messages.");
    expect(dialog).toHaveTextContent("can't be undone");
  });

  it("does not call the action while the dialog is only open (nothing confirmed)", async () => {
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));

    expect(mockedDelete).not.toHaveBeenCalled();
  });

  it("cancel closes the dialog without deleting", async () => {
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));
    await user.click(screen.getByTestId("delete-conversation-cancel"));

    await waitFor(() =>
      expect(screen.queryByTestId("delete-conversation-dialog")).not.toBeInTheDocument(),
    );
    expect(mockedDelete).not.toHaveBeenCalled();
    expect(pushSpy).not.toHaveBeenCalled();
  });

  it("confirm calls deleteConversation with the id", async () => {
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));
    await user.click(screen.getByTestId("delete-conversation-confirm"));

    await waitFor(() => expect(mockedDelete).toHaveBeenCalledTimes(1));
    expect(mockedDelete.mock.calls[0][0]).toBe("conv-1");
  });

  it("navigates back to the pipeline list and refreshes on success", async () => {
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));
    await user.click(screen.getByTestId("delete-conversation-confirm"));

    await waitFor(() => expect(pushSpy).toHaveBeenCalledWith("/conversations"));
    expect(refreshSpy).toHaveBeenCalled();
  });

  it("keeps the dialog open and shows the error when the delete fails", async () => {
    mockedDelete.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<DeleteConversation conversationId="conv-1" />);

    await user.click(screen.getByTestId("delete-conversation-button"));
    await user.click(screen.getByTestId("delete-conversation-confirm"));

    expect(await screen.findByTestId("delete-conversation-error")).toHaveTextContent(
      "Could not reach the backend.",
    );
    expect(screen.getByTestId("delete-conversation-dialog")).toBeInTheDocument();
    expect(pushSpy).not.toHaveBeenCalled();
  });
});
