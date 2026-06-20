import { render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getAnalysisStatus } from "../../../api/tracking.actions";

import { AnalysisStatusWatcher } from "./AnalysisStatusWatcher";

vi.mock("../../../api/tracking.actions", () => ({
  getAnalysisStatus: vi.fn(),
}));

const { refreshSpy } = vi.hoisted(() => ({ refreshSpy: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshSpy, push: vi.fn() }),
}));

const mockedStatus = vi.mocked(getAnalysisStatus);

describe("AnalysisStatusWatcher", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    mockedStatus.mockReset();
    refreshSpy.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("does not poll or refresh when there are no analyzing ids", () => {
    render(<AnalysisStatusWatcher ids={[]} intervalMs={1000} />);
    vi.advanceTimersByTime(5000);
    expect(mockedStatus).not.toHaveBeenCalled();
    expect(refreshSpy).not.toHaveBeenCalled();
  });

  it("polls the watched id on the interval", async () => {
    mockedStatus.mockResolvedValue({ ok: true, status: "analyzing" });
    render(<AnalysisStatusWatcher ids={["conv-1"]} intervalMs={1000} />);

    await vi.advanceTimersByTimeAsync(1000);
    expect(mockedStatus).toHaveBeenCalledWith("conv-1");
  });

  it("does NOT refresh while the status is still analyzing", async () => {
    mockedStatus.mockResolvedValue({ ok: true, status: "analyzing" });
    render(<AnalysisStatusWatcher ids={["conv-1"]} intervalMs={1000} />);

    await vi.advanceTimersByTimeAsync(3000);
    expect(refreshSpy).not.toHaveBeenCalled();
  });

  it("refreshes the route once the status flips to ready", async () => {
    mockedStatus.mockResolvedValue({ ok: true, status: "ready" });
    render(<AnalysisStatusWatcher ids={["conv-1"]} intervalMs={1000} />);

    // advanceTimersByTimeAsync fires the interval AND flushes the poll's awaited
    // chain (status fetch → router.refresh), so a direct assertion is enough —
    // waitFor would hang here because its own polling timers are faked.
    await vi.advanceTimersByTimeAsync(1000);
    expect(refreshSpy).toHaveBeenCalled();
  });

  it("refreshes when a watched conversation has disappeared (hard error)", async () => {
    mockedStatus.mockResolvedValue({ ok: false, error: "gone" });
    render(<AnalysisStatusWatcher ids={["conv-1"]} intervalMs={1000} />);

    await vi.advanceTimersByTimeAsync(1000);
    expect(refreshSpy).toHaveBeenCalled();
  });

  it("stops polling after unmount (no calls fire once cleaned up)", async () => {
    mockedStatus.mockResolvedValue({ ok: true, status: "analyzing" });
    const { unmount } = render(
      <AnalysisStatusWatcher ids={["conv-1"]} intervalMs={1000} />,
    );

    await vi.advanceTimersByTimeAsync(1000);
    const callsBeforeUnmount = mockedStatus.mock.calls.length;

    unmount();
    await vi.advanceTimersByTimeAsync(5000);
    // No further polls after the interval was torn down on unmount.
    expect(mockedStatus.mock.calls.length).toBe(callsBeforeUnmount);
  });
});
