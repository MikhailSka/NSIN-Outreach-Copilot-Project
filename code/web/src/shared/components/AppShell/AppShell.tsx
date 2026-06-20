import type { ReactNode } from "react";

import { Sidebar } from "./Sidebar";
import { TaskToaster } from "./TaskToaster";

interface AppShellProps {
  children: ReactNode;
}

/**
 * The application chrome: a sticky top app bar (the UI kit's `.appbar`) above the
 * main content region, plus the global background-task notifier (bottom-right).
 * Pages render their own `<main>` (with comfortable max-width + padding) inside
 * `children`, and own their own action buttons.
 */
export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen">
      <Sidebar />
      <div>{children}</div>
      <TaskToaster />
    </div>
  );
}
