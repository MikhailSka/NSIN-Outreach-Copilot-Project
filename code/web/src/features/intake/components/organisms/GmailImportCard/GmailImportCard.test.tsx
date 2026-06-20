import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  getImportStatus,
  importAnalyze,
  importLoad,
  importTriage,
} from "../../../api/intake.actions";
import type { ImportCounts } from "../../../types/intake.types";

import { GmailImportCard } from "./GmailImportCard";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

vi.mock("../../../api/intake.actions", () => ({
  getImportStatus: vi.fn(),
  importLoad: vi.fn(),
  importTriage: vi.fn(),
  importAnalyze: vi.fn(),
  dedupeConversations: vi.fn(async () => ({ ok: true, merged: 0 })),
}));

const mockedStatus = vi.mocked(getImportStatus);
const mockedLoad = vi.mocked(importLoad);
const mockedTriage = vi.mocked(importTriage);
const mockedAnalyze = vi.mocked(importAnalyze);

function counts(over: Partial<ImportCounts>): ImportCounts {
  return {
    total: 0,
    pending: 0,
    relevant: 0,
    notRelevant: 0,
    analyzed: 0,
    done: false,
    ...over,
  };
}

describe("GmailImportCard", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedStatus.mockReset();
    mockedLoad.mockReset();
    mockedTriage.mockReset();
    mockedAnalyze.mockReset();
    mockedStatus.mockResolvedValue({ ok: true, counts: counts({}) });
  });

  it("offers the 50 / 100 / 1000 depths when nothing is imported", async () => {
    render(<GmailImportCard />);
    expect(await screen.findByTestId("gmail-import-50")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-import-100")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-import-1000")).toBeInTheDocument();
  });

  it("runs load → triage → analyze and reports completion", async () => {
    mockedLoad.mockResolvedValue({
      ok: true,
      loaded: 2,
      target: 2,
      nextPageToken: null,
      done: true,
    });
    mockedTriage.mockResolvedValue({
      ok: true,
      processed: 2,
      counts: counts({ total: 2, relevant: 1, notRelevant: 1 }),
      done: false,
    });
    mockedAnalyze.mockResolvedValue({
      ok: true,
      processed: 1,
      counts: counts({ total: 2, notRelevant: 1, analyzed: 1, done: true }),
      done: true,
    });

    const user = userEvent.setup();
    render(<GmailImportCard />);
    await user.click(await screen.findByTestId("gmail-import-100"));

    const done = await screen.findByTestId("gmail-import-done");
    expect(done).toHaveTextContent("Imported 2");
    expect(done).toHaveTextContent("1 relevant analyzed");
    expect(mockedLoad).toHaveBeenCalledWith(100, null);
    expect(mockedTriage).toHaveBeenCalled();
    expect(mockedAnalyze).toHaveBeenCalledTimes(1);
    expect(refresh).toHaveBeenCalled();
  });

  it("imports a custom number entered in the input", async () => {
    mockedLoad.mockResolvedValue({
      ok: true,
      loaded: 7,
      target: 7,
      nextPageToken: null,
      done: true,
    });
    mockedTriage.mockResolvedValue({
      ok: true,
      processed: 0,
      counts: counts({ total: 7, notRelevant: 7, done: true }),
      done: true,
    });
    const user = userEvent.setup();
    render(<GmailImportCard />);

    await user.type(await screen.findByTestId("gmail-import-custom-input"), "7");
    await user.click(screen.getByTestId("gmail-import-custom"));

    expect(mockedLoad).toHaveBeenCalledWith(7, null);
    await screen.findByTestId("gmail-import-done");
  });

  it("disables the custom Import button until a valid number is entered", async () => {
    const user = userEvent.setup();
    render(<GmailImportCard />);
    expect(await screen.findByTestId("gmail-import-custom")).toBeDisabled();
    await user.type(screen.getByTestId("gmail-import-custom-input"), "25");
    expect(screen.getByTestId("gmail-import-custom")).toBeEnabled();
  });

  it("shows a Resume button when an import is already in progress", async () => {
    mockedStatus.mockResolvedValue({
      ok: true,
      counts: counts({ total: 10, pending: 4, relevant: 2 }),
    });
    render(<GmailImportCard />);
    expect(await screen.findByTestId("gmail-import-resume")).toBeInTheDocument();
    expect(screen.queryByTestId("gmail-import-50")).not.toBeInTheDocument();
  });

  it("surfaces an error if a stage fails", async () => {
    mockedLoad.mockResolvedValue({ ok: false, error: "Gmail not connected." });
    const user = userEvent.setup();
    render(<GmailImportCard />);
    await user.click(await screen.findByTestId("gmail-import-50"));

    await waitFor(() =>
      expect(screen.getByTestId("gmail-import-error")).toHaveTextContent(
        "Gmail not connected.",
      ),
    );
    expect(refresh).not.toHaveBeenCalled();
  });
});

// The repeatable "fetch more history" surface (mode="more") shares all machinery with
// the first-sync import but offers ADDITIVE increments (+10 / +50 / +200) and post-first-
// sync copy. Each run targets baseline + depth, so it pulls the next N OLDER threads and
// can be run again and again to reach further back without re-fetching what's already
// tracked (ADR-014).
describe("GmailImportCard (mode='more')", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedStatus.mockReset();
    mockedLoad.mockReset();
    mockedTriage.mockReset();
    mockedAnalyze.mockReset();
    mockedStatus.mockResolvedValue({ ok: true, counts: counts({}) });
  });

  it("offers the 10 / 50 / 200 fetch-more depths and the post-sync copy", async () => {
    render(<GmailImportCard mode="more" />);
    expect(await screen.findByTestId("gmail-import-10")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-import-50")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-import-200")).toBeInTheDocument();
    expect(screen.getByTestId("gmail-import-card")).toHaveTextContent(
      /fetch more gmail history/i,
    );
  });

  it("fetches a deeper slice via the same staged load → triage → analyze flow", async () => {
    mockedLoad.mockResolvedValue({
      ok: true,
      loaded: 50,
      target: 50,
      nextPageToken: null,
      done: true,
    });
    mockedTriage.mockResolvedValue({
      ok: true,
      processed: 50,
      counts: counts({ total: 50, relevant: 0, notRelevant: 50, done: true }),
      done: true,
    });
    const user = userEvent.setup();
    render(<GmailImportCard mode="more" />);

    await user.click(await screen.findByTestId("gmail-import-50"));

    // With nothing imported yet (baseline 0) the additive target equals the depth.
    expect(mockedLoad).toHaveBeenCalledWith(50, null);
    await screen.findByTestId("gmail-import-done");
  });

  it("is additive: '+50 more' targets baseline + 50 when 50 are already imported", async () => {
    // A completed first backfill leaves 50 staged (done); the mount effect captures it
    // as the baseline the next fetch builds on.
    mockedStatus.mockResolvedValue({
      ok: true,
      counts: counts({ total: 50, notRelevant: 37, analyzed: 13, done: true }),
    });
    mockedLoad.mockResolvedValue({
      ok: true,
      loaded: 100,
      target: 100,
      nextPageToken: null,
      done: true,
    });
    mockedTriage.mockResolvedValue({
      ok: true,
      processed: 0,
      counts: counts({ total: 100, notRelevant: 37, analyzed: 13, done: true }),
      done: true,
    });
    const user = userEvent.setup();
    render(<GmailImportCard mode="more" />);
    // Let the mount effect (getImportStatus → setBaseline(50)) settle before clicking,
    // so the additive target reflects the existing baseline rather than the initial 0.
    await screen.findByTestId("gmail-import-50");
    await act(async () => {});
    await user.click(screen.getByTestId("gmail-import-50"));

    // Additive: target = baseline (50) + depth (50) = 100, so the backend skips the 50
    // already staged and pulls the next 50 OLDER threads — not "reach 50 total".
    expect(mockedLoad).toHaveBeenCalledWith(100, null);
  });
});
