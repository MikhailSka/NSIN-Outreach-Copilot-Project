import Link from "next/link";

import {
  activeStatusTab,
  statusTabs,
  tabHref,
  type StatusTabKey,
} from "./StatusTabs.logic";

interface StatusTabsProps {
  /** Current `status` query value (drives which tab is highlighted). */
  status: string | undefined;
  /** Active filters (minus `status`/`page`) so each tab preserves them. */
  query: Record<string, string>;
  /** Route the tabs link to. Defaults to `/conversations`. */
  basePath?: string;
}

/**
 * Friendly Active / Closed tabs over the `status` filter (FR-12 archive model:
 * open = active, closed = archived). "All" clears the status filter. Rendered as
 * server-side links so the active tab reflects `searchParams` with no client JS.
 */
export function StatusTabs({ status, query, basePath = "/conversations" }: StatusTabsProps) {
  const active: StatusTabKey = activeStatusTab(status);

  return (
    <nav
      data-testid="status-tabs"
      aria-label="Filter conversations by status"
      className="inline-flex items-center gap-1 rounded-full border border-line bg-white/[0.03] p-[3px]"
    >
      {statusTabs.map((tab) => {
        const isActive = tab.key === active;
        return (
          <Link
            key={tab.key}
            href={tabHref(basePath, query, tab)}
            data-testid={`status-tab-${tab.key}`}
            aria-current={isActive ? "page" : undefined}
            className={`rounded-full px-3.5 py-1.5 text-[12.5px] font-semibold transition-colors ${
              isActive
                ? "bg-accent-soft text-white shadow-[inset_0_0_0_1px_var(--color-line)]"
                : "text-muted hover:text-fg-soft"
            }`}
          >
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
