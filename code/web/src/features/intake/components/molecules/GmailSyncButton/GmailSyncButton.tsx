"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { removeTask, upsertTask } from "@/shared/lib/task-store";

import { getSyncProgress, startGmailSync } from "../../../api/intake.actions";
import type { SyncProgressView } from "../../../types/intake.types";

/** How often to poll the background sync's progress while it runs. */
const POLL_MS = 1000;

/** Stable task id so progress updates the same corner toast in place. */
const TASK_ID = "gmail-sync";

type SyncState =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "running"; progress: SyncProgressView | null }
  | { kind: "done"; progress: SyncProgressView }
  | { kind: "error"; message: string };

/**
 * FR-02 / ADR-014 incremental sync trigger. One click starts the BACKGROUND sync
 * (POST /intake/sync/start) and polls its progress; the button just disables while
 * it runs. Progress + the final result surface in the global background-task
 * notifier (bottom-right corner toast) via {@link upsertTask}, so the user can keep
 * working and still watch the sync — alongside any other in-flight task. On
 * completion it refreshes the dashboard so the new conversations show. Rendered only
 * once Gmail is connected AND backfilled.
 */
export function GmailSyncButton() {
  const router = useRouter();
  const [state, setState] = useState<SyncState>({ kind: "idle" });
  const running = state.kind === "starting" || state.kind === "running";

  async function handleSync() {
    setState({ kind: "starting" });
    const started = await startGmailSync();
    if (!started.ok) {
      setState({ kind: "error", message: started.error });
      return;
    }
    // The polling effect (keyed on the "running" state) takes over from here.
    setState({ kind: "running", progress: null });
  }

  // While a background sync is in flight, poll its progress every POLL_MS.
  useEffect(() => {
    if (state.kind !== "running") return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function poll() {
      const progress = await getSyncProgress();
      if (cancelled) return;
      if (progress.done) {
        setState({ kind: "done", progress });
        if (progress.ok && progress.captured > 0) router.refresh();
        return;
      }
      setState({ kind: "running", progress });
      timer = setTimeout(() => void poll(), POLL_MS);
    }

    void poll();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.kind, router]);

  // Mirror the sync state into the global task store so the corner toast reflects it.
  useEffect(() => {
    if (state.kind === "idle") {
      removeTask(TASK_ID);
      return;
    }
    if (state.kind === "starting") {
      upsertTask({ id: TASK_ID, label: "Syncing Gmail", status: "running", progress: null, detail: "Starting…" });
      return;
    }
    if (state.kind === "running") {
      const p = state.progress;
      const pct = p && p.found > 0 ? Math.round((p.processed / p.found) * 100) : null;
      upsertTask({
        id: TASK_ID,
        label: "Syncing Gmail",
        status: "running",
        progress: pct,
        detail: p
          ? `${p.processed}${p.found > 0 ? ` / ${p.found}` : ""} processed`
          : "Reading mailbox…",
      });
      return;
    }
    if (state.kind === "done") {
      const p = state.progress;
      upsertTask({
        id: TASK_ID,
        label: p.ok ? "Gmail synced" : "Sync finished",
        status: p.ok ? "done" : "error",
        progress: 100,
        detail: p.ok
          ? `+${p.captured} new · ${p.skipped} already seen`
          : (p.error ?? "Sync failed."),
      });
      const timer = setTimeout(() => removeTask(TASK_ID), 5000);
      return () => clearTimeout(timer);
    }
    // error
    upsertTask({ id: TASK_ID, label: "Sync failed", status: "error", progress: null, detail: state.message });
    const timer = setTimeout(() => removeTask(TASK_ID), 6000);
    return () => clearTimeout(timer);
  }, [state]);

  // If the button unmounts (navigation) mid-sync, drop its toast — the poll has stopped.
  useEffect(() => () => removeTask(TASK_ID), []);

  return (
    <Button
      type="button"
      variant="secondary"
      data-testid="gmail-sync"
      onClick={handleSync}
      disabled={running}
    >
      {running ? "Syncing…" : "Sync Gmail"}
    </Button>
  );
}
