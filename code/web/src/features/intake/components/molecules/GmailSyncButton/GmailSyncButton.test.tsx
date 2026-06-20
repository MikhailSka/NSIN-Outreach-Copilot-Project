import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { TaskToaster } from "@/shared/components/AppShell/TaskToaster";
import { removeTask } from "@/shared/lib/task-store";

import { getSyncProgress, startGmailSync } from "../../../api/intake.actions";
import type { SyncProgressView } from "../../../types/intake.types";

import { GmailSyncButton } from "./GmailSyncButton";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

vi.mock("../../../api/intake.actions", () => ({
  startGmailSync: vi.fn(),
  getSyncProgress: vi.fn(),
}));

const mockedStart = vi.mocked(startGmailSync);
const mockedProgress = vi.mocked(getSyncProgress);

function progress(over: Partial<SyncProgressView>): SyncProgressView {
  return {
    running: false,
    processed: 0,
    found: 0,
    captured: 0,
    discarded: 0,
    skipped: 0,
    done: false,
    ok: false,
    error: null,
    ...over,
  };
}

/** The button drives the corner toast through the global store, so render both. */
function renderWithToaster() {
  return render(
    <>
      <GmailSyncButton />
      <TaskToaster />
    </>,
  );
}

describe("GmailSyncButton", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedStart.mockReset();
    mockedProgress.mockReset();
    removeTask("gmail-sync");
  });

  it("renders the Sync Gmail button", () => {
    render(<GmailSyncButton />);
    expect(screen.getByTestId("gmail-sync")).toHaveTextContent(/sync gmail/i);
  });

  it("disables the button and surfaces progress + counts in the task toast, then refreshes", async () => {
    mockedStart.mockResolvedValue({ ok: true });
    mockedProgress
      .mockResolvedValueOnce(progress({ running: true, processed: 1, found: 2, captured: 1 }))
      .mockResolvedValueOnce(
        progress({ done: true, ok: true, processed: 2, found: 2, captured: 2, skipped: 5 }),
      );
    const user = userEvent.setup();
    renderWithToaster();

    await user.click(screen.getByTestId("gmail-sync"));

    // The button disables while syncing.
    await waitFor(() => expect(screen.getByTestId("gmail-sync")).toBeDisabled());

    // The corner toast carries the result counts; the dashboard refresh fires.
    const toast = await screen.findByTestId("task-toast-gmail-sync");
    await waitFor(() => expect(toast).toHaveTextContent("+2 new"));
    expect(toast).toHaveTextContent("5 already seen");
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("surfaces a recorded backend error via the task toast", async () => {
    mockedStart.mockResolvedValue({ ok: true });
    mockedProgress.mockResolvedValue(
      progress({ done: true, ok: false, error: "Gmail is not connected." }),
    );
    const user = userEvent.setup();
    renderWithToaster();

    await user.click(screen.getByTestId("gmail-sync"));

    expect(await screen.findByTestId("task-toast-gmail-sync")).toHaveTextContent(
      "Gmail is not connected.",
    );
    expect(refresh).not.toHaveBeenCalled();
  });

  it("shows an error and does not poll when the start request fails", async () => {
    mockedStart.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    renderWithToaster();

    await user.click(screen.getByTestId("gmail-sync"));

    expect(await screen.findByTestId("task-toast-gmail-sync")).toHaveTextContent(
      "Could not reach the backend.",
    );
    expect(mockedProgress).not.toHaveBeenCalled();
    expect(refresh).not.toHaveBeenCalled();
  });
});
