import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { clearApiKey, resetHistory } from "../../../api/settings.actions";
import type { Settings } from "../../../types/settings.types";

import { DataManagement } from "./DataManagement";

vi.mock("../../../api/settings.actions", () => ({
  resetHistory: vi.fn(),
  clearApiKey: vi.fn(),
}));

const mockedReset = vi.mocked(resetHistory);
const mockedClear = vi.mocked(clearApiKey);

const base: Settings = {
  llmProvider: "gemini",
  llmModel: "gemini-1.5-flash",
  ollamaBaseUrl: "http://localhost:11434",
  ollamaDevice: "gpu",
  geminiKeySet: true,
  actionConfig: {},
  gmailClientSet: false,
  gmailConnected: false,
  gmailBackfilled: false,
};

describe("DataManagement", () => {
  beforeEach(() => {
    mockedReset.mockReset();
    mockedReset.mockResolvedValue({
      ok: true,
      counts: { conversations: 3, contacts: 2, importedEmails: 5 },
    });
    mockedClear.mockReset();
    mockedClear.mockResolvedValue({
      ok: true,
      provider: "gemini",
      cleared: true,
      error: null,
    });
  });

  it("renders the reset-history and clear-key controls", () => {
    render(<DataManagement settings={base} />);
    expect(screen.getByTestId("reset-history-button")).toBeInTheDocument();
    expect(screen.getByTestId("clear-key-button")).toBeInTheDocument();
    expect(screen.getByTestId("data-management")).toBeInTheDocument();
  });

  it("confirms then resets history and shows the counts", async () => {
    const user = userEvent.setup();
    render(<DataManagement settings={base} />);

    // No call until confirmed.
    await user.click(screen.getByTestId("reset-history-button"));
    expect(mockedReset).not.toHaveBeenCalled();

    const dialog = await screen.findByTestId("reset-history-confirm-dialog-dialog");
    expect(dialog).toHaveTextContent(/can.t be undone/i);

    await user.click(screen.getByTestId("reset-history-confirm-dialog-confirm"));

    await waitFor(() => expect(mockedReset).toHaveBeenCalledTimes(1));
    expect(await screen.findByTestId("reset-history-result")).toHaveTextContent(
      /3 conversation/i,
    );
  });

  it("does not reset history when the dialog is cancelled", async () => {
    const user = userEvent.setup();
    render(<DataManagement settings={base} />);
    await user.click(screen.getByTestId("reset-history-button"));
    await screen.findByTestId("reset-history-confirm-dialog-dialog");
    await user.click(screen.getByTestId("reset-history-confirm-dialog-cancel"));
    expect(mockedReset).not.toHaveBeenCalled();
  });

  it("clears the stored key behind a confirm and reports the result", async () => {
    const user = userEvent.setup();
    render(<DataManagement settings={base} />);

    await user.click(screen.getByTestId("clear-key-button"));
    const dialog = await screen.findByTestId("clear-key-confirm-dialog-dialog");
    expect(dialog).toHaveTextContent(/Gemini/);

    await user.click(screen.getByTestId("clear-key-confirm-dialog-confirm"));

    await waitFor(() => expect(mockedClear).toHaveBeenCalledWith("gemini"));
    expect(await screen.findByTestId("clear-key-result")).toHaveTextContent(/cleared/i);
  });

  it("reports a no-op clear when nothing was stored", async () => {
    mockedClear.mockResolvedValue({
      ok: true,
      provider: "gemini",
      cleared: false,
      error: null,
    });
    const user = userEvent.setup();
    render(<DataManagement settings={base} />);
    await user.click(screen.getByTestId("clear-key-button"));
    await user.click(
      await screen.findByTestId("clear-key-confirm-dialog-confirm"),
    );
    expect(await screen.findByTestId("clear-key-result")).toHaveTextContent(
      /no stored key/i,
    );
  });

  it("disables the clear-key button when no key is stored", () => {
    render(<DataManagement settings={{ ...base, geminiKeySet: false }} />);
    expect(screen.getByTestId("clear-key-button")).toBeDisabled();
    expect(screen.getByTestId("clear-key-status")).toHaveTextContent(/no key/i);
  });
});
