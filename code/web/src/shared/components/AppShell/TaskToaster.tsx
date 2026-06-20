"use client";

import { useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import {
  getTasksSnapshot,
  subscribeTasks,
  type BackgroundTask,
} from "@/shared/lib/task-store";
import { ProgressBar } from "../ui/ProgressBar";

const EMPTY: BackgroundTask[] = [];

/**
 * Bottom-right stack of in-flight background tasks (Gmail sync, analysis, …). Reads
 * the global task store; renders nothing when idle. Portaled to `document.body` and
 * `pointer-events-none` so it overlays without blocking the page; each toast re-enables
 * its own pointer events. Mounted once in the app shell.
 */
export function TaskToaster() {
  const tasks = useSyncExternalStore(subscribeTasks, getTasksSnapshot, () => EMPTY);

  if (typeof document === "undefined" || tasks.length === 0) return null;

  return createPortal(
    <div
      data-testid="task-toaster"
      className="pointer-events-none fixed bottom-4 right-4 z-[80] flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
    >
      {tasks.map((task) => (
        <div
          key={task.id}
          data-testid={`task-toast-${task.id}`}
          className="glass pointer-events-auto rounded-[14px] p-3.5 shadow-pop"
        >
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-fg">{task.label}</span>
            <span
              aria-hidden="true"
              className={`h-2 w-2 shrink-0 rounded-full ${
                task.status === "done"
                  ? "bg-good"
                  : task.status === "error"
                    ? "bg-bad"
                    : "animate-pulse bg-accent"
              }`}
            />
          </div>
          {task.status === "running" ? (
            <ProgressBar value={task.progress} label={task.label} />
          ) : null}
          {task.detail ? (
            <p
              className={`mt-1.5 text-xs ${
                task.status === "error" ? "text-bad" : "text-muted"
              }`}
            >
              {task.detail}
            </p>
          ) : null}
        </div>
      ))}
    </div>,
    document.body,
  );
}
