"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { getAnalysisStatus } from "../../../api/tracking.actions";

import type { AnalysisStatusWatcherProps } from "./AnalysisStatusWatcher.types";

/**
 * Live-updates the page while a background analysis runs (ADR-006). Given the ids
 * currently shown as "analyzing", it polls `getAnalysisStatus` every `intervalMs` and
 * calls `router.refresh()` as soon as ANY id flips away from "analyzing" (ready /
 * failed) or its conversation is gone. The refresh re-renders the server components
 * with the new persisted status, which feeds a fresh (smaller) `ids` list back in.
 *
 * It renders nothing. Because the status is PERSISTED, any page load already reflects
 * it — this watcher only removes the need for a manual refresh. Polling is fully torn
 * down on unmount (navigating away) and whenever the id set changes, so it never leaks
 * timers or fires after the component is gone.
 */
export function AnalysisStatusWatcher({
  ids,
  intervalMs = 2000,
}: AnalysisStatusWatcherProps) {
  const router = useRouter();
  // A stable primitive key so the effect re-subscribes only when the set changes.
  const key = ids.join(",");

  useEffect(() => {
    if (ids.length === 0) {
      return;
    }

    let cancelled = false;

    async function poll(): Promise<void> {
      const results = await Promise.all(ids.map((id) => getAnalysisStatus(id)));
      if (cancelled) {
        return;
      }
      // Refresh once if any watched conversation is no longer analyzing (done/failed)
      // or has disappeared (hard error) — the server re-render carries the new status.
      const settled = results.some(
        (result) => !result.ok || result.status !== "analyzing",
      );
      if (settled) {
        router.refresh();
      }
    }

    const timer = setInterval(() => {
      void poll();
    }, intervalMs);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
    // `key` stands in for `ids` (a new array identity each render would otherwise
    // re-run this effect every render); `router`/`intervalMs` are stable.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, intervalMs]);

  return null;
}
