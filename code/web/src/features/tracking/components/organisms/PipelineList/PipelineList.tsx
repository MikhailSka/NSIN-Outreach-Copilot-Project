import Link from "next/link";

import { AnalysisStatusWatcher } from "../../molecules/AnalysisStatusWatcher";
import { ConversationRow } from "../../molecules/ConversationRow";
import type { ConversationListItem } from "../../../types/tracking.types";

interface PipelineListProps {
  items: ConversationListItem[];
  total: number;
  page: number;
  pageSize: number;
  /** The active query params (minus `page`) so pagination preserves the filters. */
  query: Record<string, string>;
  /** Route the pagination target. Defaults to `/conversations`. */
  basePath?: string;
}

/** Build a list href for a target page, preserving the current filters. */
function pageHref(basePath: string, query: Record<string, string>, page: number): string {
  const params = new URLSearchParams(query);
  if (page > 1) params.set("page", String(page));
  else params.delete("page");
  const qs = params.toString();
  return qs.length > 0 ? `${basePath}?${qs}` : basePath;
}

/**
 * FR-12 pipeline list organism: the conversation rows (already sorted
 * needs-response-first by the API), the total count, and simple Prev/Next
 * pagination. Shows a friendly empty state when there are no conversations.
 * Filtering is owned by FilterControls, composed above this list.
 */
export function PipelineList({
  items,
  total,
  page,
  pageSize,
  query,
  basePath = "/conversations",
}: PipelineListProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const hasPrev = page > 1;
  const hasNext = page < totalPages;
  // The ids whose background pipeline is still running, so the watcher live-refreshes
  // the list when any finishes (ADR-006). Empty when nothing is in flight.
  const analyzingIds = items
    .filter((item) => item.analysisStatus === "analyzing")
    .map((item) => item.id);

  return (
    <div data-testid="pipeline-list" className="space-y-5">
      <AnalysisStatusWatcher ids={analyzingIds} />

      <p data-testid="pipeline-total" className="text-sm text-muted">
        {total} conversation{total === 1 ? "" : "s"}
      </p>

      {items.length === 0 ? (
        <div
          data-testid="pipeline-empty"
          className="glass flex flex-col items-center rounded-[18px] border-dashed border-line-strong p-12 text-center"
        >
          <span
            aria-hidden="true"
            className="flex h-12 w-12 items-center justify-center rounded-full bg-accent-soft text-accent-text"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
          </span>
          <p className="mt-3 text-sm font-medium text-fg">No conversations yet</p>
          <p className="mt-1 text-sm text-muted">
            Paste a message to start tracking an inbound conversation.
          </p>
          <Link
            href="/new"
            data-testid="pipeline-empty-cta"
            className="accent-grad mt-4 inline-flex items-center rounded-full px-[18px] py-2.5 text-sm font-semibold text-white shadow-[var(--shadow-accent)] transition-[filter] hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
          >
            Paste a message
          </Link>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => (
            <li key={item.id}>
              <ConversationRow item={item} />
            </li>
          ))}
        </ul>
      )}

      {totalPages > 1 ? (
        <nav
          data-testid="pipeline-pagination"
          aria-label="Pipeline pagination"
          className="flex items-center justify-between border-t border-line pt-4 text-sm"
        >
          {hasPrev ? (
            <Link
              href={pageHref(basePath, query, page - 1)}
              data-testid="pipeline-prev"
              className="rounded-[10px] border border-line-strong bg-glass px-3 py-1.5 font-semibold text-fg-soft transition-colors hover:bg-glass-2 hover:text-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
            >
              &larr; Previous
            </Link>
          ) : (
            <span
              data-testid="pipeline-prev-disabled"
              className="rounded-[10px] border border-line px-3 py-1.5 text-muted-soft"
            >
              &larr; Previous
            </span>
          )}

          <span className="text-muted">
            Page {page} of {totalPages}
          </span>

          {hasNext ? (
            <Link
              href={pageHref(basePath, query, page + 1)}
              data-testid="pipeline-next"
              className="rounded-[10px] border border-line-strong bg-glass px-3 py-1.5 font-semibold text-fg-soft transition-colors hover:bg-glass-2 hover:text-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
            >
              Next &rarr;
            </Link>
          ) : (
            <span
              data-testid="pipeline-next-disabled"
              className="rounded-[10px] border border-line px-3 py-1.5 text-muted-soft"
            >
              Next &rarr;
            </span>
          )}
        </nav>
      ) : null}
    </div>
  );
}
