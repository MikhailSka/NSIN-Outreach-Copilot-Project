import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConfirmDialog } from "./ConfirmDialog";

describe("ConfirmDialog", () => {
  it("renders the consequence text and derives testids from testId", () => {
    render(
      <ConfirmDialog
        open
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    expect(screen.getByTestId("reset-history-dialog")).toHaveTextContent(
      "Deletes all conversations.",
    );
    expect(screen.getByTestId("reset-history-confirm")).toHaveTextContent(
      "Reset history",
    );
    expect(screen.getByTestId("reset-history-cancel")).toBeInTheDocument();
  });

  it("renders nothing when closed", () => {
    render(
      <ConfirmDialog
        open={false}
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    expect(screen.queryByTestId("reset-history-dialog")).not.toBeInTheDocument();
  });

  it("calls onConfirm when the confirm button is clicked", () => {
    const onConfirm = vi.fn();
    render(
      <ConfirmDialog
        open
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        onConfirm={onConfirm}
        onCancel={vi.fn()}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    fireEvent.click(screen.getByTestId("reset-history-confirm"));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("calls onCancel from the cancel button and the backdrop", () => {
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        onConfirm={vi.fn()}
        onCancel={onCancel}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    fireEvent.click(screen.getByTestId("reset-history-cancel"));
    fireEvent.click(screen.getByTestId("modal-backdrop"));
    expect(onCancel).toHaveBeenCalledTimes(2);
  });

  it("shows the busy label and blocks confirm, cancel, and dismissal while busy", () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open
        busy
        busyLabel="Resetting…"
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        onConfirm={onConfirm}
        onCancel={onCancel}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    expect(screen.getByTestId("reset-history-confirm")).toHaveTextContent("Resetting…");
    fireEvent.click(screen.getByTestId("reset-history-confirm"));
    fireEvent.click(screen.getByTestId("reset-history-cancel"));
    fireEvent.click(screen.getByTestId("modal-backdrop"));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onConfirm).not.toHaveBeenCalled();
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("surfaces an error and keeps the dialog open", () => {
    render(
      <ConfirmDialog
        open
        title="Reset history?"
        confirmLabel="Reset history"
        testId="reset-history"
        error="Could not reach the backend."
        onConfirm={vi.fn()}
        onCancel={vi.fn()}
      >
        Deletes all conversations.
      </ConfirmDialog>,
    );
    expect(screen.getByTestId("reset-history-error")).toHaveTextContent(
      "Could not reach the backend.",
    );
    expect(screen.getByTestId("reset-history-dialog")).toBeInTheDocument();
  });
});
