// A tiny global store for in-flight background tasks (Gmail sync, analysis, …),
// surfaced by the TaskToaster as corner notifications so progress stays visible
// even while the user does other things. Framework-free: a Map + listeners read
// via useSyncExternalStore. Keyed by a stable task id so re-runs replace, not stack.

export type TaskStatus = "running" | "done" | "error";

export interface BackgroundTask {
  /** Stable id (e.g. "gmail-sync"); upserting the same id updates the toast in place. */
  id: string;
  label: string;
  status: TaskStatus;
  /** 0–100 for a determinate bar, or null for an indeterminate shimmer. */
  progress: number | null;
  /** Optional one-line detail under the bar (e.g. "12 / 40 processed"). */
  detail?: string;
}

const tasks = new Map<string, BackgroundTask>();
let snapshot: BackgroundTask[] = [];
const listeners = new Set<() => void>();

function emit(): void {
  snapshot = Array.from(tasks.values());
  for (const listener of listeners) listener();
}

/** Add or replace a task (by id) and notify subscribers. */
export function upsertTask(task: BackgroundTask): void {
  tasks.set(task.id, task);
  emit();
}

/** Remove a task (e.g. a few seconds after it finishes). */
export function removeTask(id: string): void {
  if (tasks.delete(id)) emit();
}

export function subscribeTasks(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getTasksSnapshot(): BackgroundTask[] {
  return snapshot;
}
