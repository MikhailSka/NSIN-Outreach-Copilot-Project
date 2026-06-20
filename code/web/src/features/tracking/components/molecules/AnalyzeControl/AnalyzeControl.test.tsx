import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { analyzeConversation } from "../../../api/tracking.actions";

import { AnalyzeControl } from "./AnalyzeControl";

vi.mock("../../../api/tracking.actions", () => ({
  analyzeConversation: vi.fn(),
}));

const { refreshSpy } = vi.hoisted(() => ({ refreshSpy: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshSpy, push: vi.fn() }),
}));

const mockedAnalyze = vi.mocked(analyzeConversation);

describe("AnalyzeControl", () => {
  beforeEach(() => {
    mockedAnalyze.mockReset();
    refreshSpy.mockReset();
    // The endpoint now schedules a background pass and returns the new status.
    mockedAnalyze.mockResolvedValue({ ok: true, status: "analyzing" });
  });

  it("shows 'Not analyzed' and an Analyze button when no extraction exists", () => {
    render(<AnalyzeControl conversationId="conv-1" hasExtraction={false} />);
    expect(screen.getByTestId("analysis-status")).toHaveTextContent("Not analyzed");
    expect(screen.getByTestId("analyze-menu-run")).toHaveTextContent("Analyze");
  });

  it("shows 'Analyzed' and a Re-analyze button when an extraction exists", () => {
    render(<AnalyzeControl conversationId="conv-1" hasExtraction />);
    expect(screen.getByTestId("analysis-status")).toHaveTextContent("Analyzed");
    expect(screen.getByTestId("analyze-menu-run")).toHaveTextContent("Re-analyze");
  });

  it("shows 'Analyzing…' immediately when a background pass is already in flight", () => {
    render(
      <AnalyzeControl conversationId="conv-1" hasExtraction={false} isAnalyzing />,
    );
    expect(screen.getByTestId("analysis-status")).toHaveTextContent("Analyzing");
    expect(screen.getByTestId("analyze-button")).toBeDisabled();
  });

  it("calls analyzeConversation with the id when clicked", async () => {
    const user = userEvent.setup();
    render(<AnalyzeControl conversationId="conv-1" hasExtraction={false} />);

    await user.click(screen.getByTestId("analyze-menu-run"));

    await waitFor(() => expect(mockedAnalyze).toHaveBeenCalledTimes(1));
    expect(mockedAnalyze.mock.calls[0][0]).toBe("conv-1");
  });

  it("refreshes the route after scheduling so the persisted status shows", async () => {
    const user = userEvent.setup();
    render(<AnalyzeControl conversationId="conv-1" hasExtraction={false} />);

    await user.click(screen.getByTestId("analyze-menu-run"));

    await waitFor(() => expect(refreshSpy).toHaveBeenCalled());
  });

  it("keeps showing 'Analyzing…' after a successful schedule", async () => {
    const user = userEvent.setup();
    render(<AnalyzeControl conversationId="conv-1" hasExtraction={false} />);

    await user.click(screen.getByTestId("analyze-menu-run"));

    await waitFor(() =>
      expect(screen.getByTestId("analyze-button")).toHaveTextContent(/Analyzing/i),
    );
    expect(screen.getByTestId("analyze-button")).toBeDisabled();
  });

  it("does not refresh when scheduling fails", async () => {
    mockedAnalyze.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<AnalyzeControl conversationId="conv-1" hasExtraction={false} />);

    await user.click(screen.getByTestId("analyze-menu-run"));

    await waitFor(() =>
      expect(screen.getByTestId("analysis-error")).toBeInTheDocument(),
    );
    expect(refreshSpy).not.toHaveBeenCalled();
  });

  it("surfaces a hard error when scheduling fails", async () => {
    mockedAnalyze.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<AnalyzeControl conversationId="conv-1" hasExtraction />);

    await user.click(screen.getByTestId("analyze-menu-run"));

    expect(await screen.findByTestId("analysis-error")).toHaveTextContent("Could not reach");
  });
});
