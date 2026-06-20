import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { updateConversation } from "../../../api/tracking.actions";
import type { Conversation } from "../../../types/tracking.types";

import { ConversationControls } from "./ConversationControls";

vi.mock("../../../api/tracking.actions", () => ({
  updateConversation: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedUpdate = vi.mocked(updateConversation);

const baseConversation: Conversation = {
  id: "conv-1",
  contactId: "contact-1",
  hiringCompany: "Acme Corp",
  roleTitle: "Solution Architect",
  channel: "linkedin",
  direction: "inbound",
  status: "open",
  stage: "researching",
  outcome: null,
  needsResponse: true,
  analysisStatus: "ready",
  nextAction: null,
  notes: "Some notes",
  createdAt: "2026-05-01T00:00:00Z",
  updatedAt: "2026-05-31T00:00:00Z",
};

describe("ConversationControls", () => {
  beforeEach(() => {
    mockedUpdate.mockReset();
    mockedUpdate.mockResolvedValue({ ok: true });
  });

  it("renders the stage and status controls", () => {
    render(<ConversationControls conversation={baseConversation} />);
    expect(screen.getByTestId("controls-stage")).toBeInTheDocument();
    expect(screen.getByTestId("controls-status")).toBeInTheDocument();
    // Notes textarea has been removed — notes now live in NotesPanel.
    expect(screen.queryByTestId("controls-notes")).not.toBeInTheDocument();
  });

  it("pre-fills the stage and status from the conversation", () => {
    render(<ConversationControls conversation={baseConversation} />);
    expect(screen.getByTestId("controls-stage")).toHaveTextContent("Researching");
    expect(screen.getByTestId("controls-status")).toHaveTextContent("Open");
  });

  it("hides the outcome field until the stage is closed", async () => {
    render(<ConversationControls conversation={baseConversation} />);

    expect(screen.queryByTestId("controls-outcome")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("controls-stage"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Closed" }));
    expect(screen.getByTestId("controls-outcome")).toBeInTheDocument();
  });

  it("calls updateConversation with the changed stage", async () => {
    const user = userEvent.setup();
    render(<ConversationControls conversation={baseConversation} />);

    fireEvent.click(screen.getByTestId("controls-stage"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Interview" }));
    await user.click(screen.getByTestId("controls-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    const [id, patch] = mockedUpdate.mock.calls[0];
    expect(id).toBe("conv-1");
    expect(patch.stage).toBe("interview");
  });

  it("includes the outcome when closing the conversation", async () => {
    const user = userEvent.setup();
    render(<ConversationControls conversation={baseConversation} />);

    fireEvent.click(screen.getByTestId("controls-stage"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Closed" }));
    fireEvent.click(screen.getByTestId("controls-outcome"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Won" }));
    await user.click(screen.getByTestId("controls-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    const [, patch] = mockedUpdate.mock.calls[0];
    expect(patch.stage).toBe("closed");
    expect(patch.outcome).toBe("won");
  });

  it("surfaces the 422 close-without-outcome error inline", async () => {
    mockedUpdate.mockResolvedValue({
      ok: false,
      error: "Closing a conversation requires an outcome.",
    });
    const user = userEvent.setup();
    render(<ConversationControls conversation={baseConversation} />);

    fireEvent.click(screen.getByTestId("controls-stage"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Closed" }));
    await user.click(screen.getByTestId("controls-save"));

    expect(await screen.findByTestId("controls-error")).toHaveTextContent(
      "requires an outcome",
    );
  });

  it("shows a success message after a successful update", async () => {
    const user = userEvent.setup();
    render(<ConversationControls conversation={baseConversation} />);

    fireEvent.click(screen.getByTestId("controls-status"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Snoozed" }));
    await user.click(screen.getByTestId("controls-save"));

    expect(await screen.findByTestId("controls-success")).toBeInTheDocument();
  });

  it("does not send a stage change when only the status changed", async () => {
    const user = userEvent.setup();
    render(<ConversationControls conversation={baseConversation} />);

    fireEvent.click(screen.getByTestId("controls-status"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Snoozed" }));
    await user.click(screen.getByTestId("controls-save"));

    await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(1));
    const [, patch] = mockedUpdate.mock.calls[0];
    expect(patch.status).toBe("snoozed");
    expect(patch.stage).toBeUndefined();
  });
});
