import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { disconnectGmail, runGmailPoll } from "../../../api/settings.actions";
import type { Settings } from "../../../types/settings.types";

import { GmailSettings } from "./GmailSettings";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

vi.mock("../../../api/settings.actions", () => ({
  runGmailPoll: vi.fn(),
  disconnectGmail: vi.fn(),
}));

const mockedPoll = vi.mocked(runGmailPoll);
const mockedDisconnect = vi.mocked(disconnectGmail);

const base: Settings = {
  llmProvider: "fake",
  llmModel: "gemini-1.5-flash",
  ollamaBaseUrl: "http://localhost:11434",
  ollamaDevice: "gpu",
  geminiKeySet: false,
  actionConfig: {},
  gmailClientSet: false,
  gmailConnected: false,
  gmailBackfilled: false,
};

describe("GmailSettings", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedPoll.mockReset();
    mockedDisconnect.mockReset();
    mockedDisconnect.mockResolvedValue({ ok: true });
  });

  it("shows a configure-env message and no Connect button when the OAuth client is unset", () => {
    render(<GmailSettings settings={base} />);
    expect(screen.getByTestId("gmail-status")).toHaveTextContent(/not configured/i);
    expect(screen.getByTestId("gmail-not-configured")).toHaveTextContent(
      /GMAIL_OAUTH_CLIENT_ID/,
    );
    expect(screen.queryByTestId("gmail-connect")).not.toBeInTheDocument();
  });

  it("shows the Connect button when the client is configured but not connected", () => {
    render(<GmailSettings settings={{ ...base, gmailClientSet: true }} />);
    expect(screen.getByTestId("gmail-status")).toHaveTextContent(/not connected/i);
    expect(screen.getByTestId("gmail-connect")).toBeInTheDocument();
    expect(screen.queryByTestId("gmail-not-configured")).not.toBeInTheDocument();
  });

  it("shows poll + disconnect controls when connected", () => {
    render(<GmailSettings settings={{ ...base, gmailClientSet: true, gmailConnected: true }} />);
    expect(screen.getByTestId("gmail-status")).toHaveTextContent(/connected/i);
    expect(screen.getByTestId("gmail-poll")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-disconnect")).toBeInTheDocument();
    expect(screen.queryByTestId("gmail-connect")).not.toBeInTheDocument();
  });

  it("polls and shows the captured/discarded counts when connected", async () => {
    mockedPoll.mockResolvedValue({
      ok: true,
      status: 200,
      body: { captured: 3, discarded: 1, skipped: 2 },
    });
    const user = userEvent.setup();
    render(<GmailSettings settings={{ ...base, gmailConnected: true }} />);

    await user.click(screen.getByTestId("gmail-poll"));

    const result = await screen.findByTestId("gmail-poll-result");
    expect(result).toHaveTextContent("3");
    expect(result).toHaveTextContent("1");
  });

  it("disconnects and refreshes when connected", async () => {
    const user = userEvent.setup();
    render(<GmailSettings settings={{ ...base, gmailConnected: true }} />);

    await user.click(screen.getByTestId("gmail-disconnect"));

    await waitFor(() => expect(mockedDisconnect).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("shows a success message after the OAuth redirect back", () => {
    render(<GmailSettings settings={base} connectFeedback="connected" />);
    expect(screen.getByTestId("gmail-connected-msg")).toBeInTheDocument();
  });
});
