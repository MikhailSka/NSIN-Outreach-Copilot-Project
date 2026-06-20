"use client";

import Link from "next/link";
import { useState } from "react";

import { formatUpdated } from "../../../lib/format";
import type {
  DashboardConversation,
  DashboardGoalFit,
  DashboardStage,
} from "../../../types/dashboard.types";

type Filter = "all" | "needs" | "good";

const segments: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "needs", label: "Needs reply" },
  { key: "good", label: "Good fit" },
];

const stageLabels: Record<DashboardStage, string> = {
  new: "New",
  researching: "Researching",
  replied: "Replied",
  in_conversation: "In conversation",
  interview: "Interview",
  offer: "Offer",
  closed: "Closed",
};

const fitColor: Record<DashboardGoalFit, string> = {
  on_target: "var(--color-good)",
  below_target: "var(--color-warn)",
  off_target: "var(--color-muted-soft)",
};

/** Up-to-two-letter initials for the company avatar. */
function initials(company: string | null): string {
  const name = (company ?? "?").trim();
  if (!name) return "?";
  const words = name.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return (words[0]![0]! + words[1]![0]!).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

interface ConversationsPreviewProps {
  conversations: DashboardConversation[];
  activeTotal: number;
}

/**
 * The dashboard's Conversations panel (prototype `main-grid` left column): the
 * active threads with an All / Needs reply / Good fit segmented filter (client-side
 * over the already-fetched list), each row linking to the conversation detail.
 */
export function ConversationsPreview({ conversations, activeTotal }: ConversationsPreviewProps) {
  const [filter, setFilter] = useState<Filter>("all");
  const filtered = conversations.filter((c) =>
    filter === "needs" ? c.needsResponse : filter === "good" ? c.goalFit === "on_target" : true,
  );

  return (
    <section
      data-testid="dashboard-conversations"
      className="glass flex flex-col overflow-hidden rounded-[18px]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <div>
          <h2 className="text-[15px] font-bold text-fg">Conversations</h2>
          <p className="text-xs text-muted">
            {activeTotal} active thread{activeTotal === 1 ? "" : "s"}
          </p>
        </div>
        <div className="inline-flex items-center gap-1 rounded-full border border-line bg-white/[0.03] p-[3px]">
          {segments.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              data-testid={`dashboard-conv-filter-${key}`}
              aria-pressed={filter === key}
              onClick={() => setFilter(key)}
              className={`rounded-full px-3 py-1.5 text-[12.5px] font-semibold transition-colors ${
                filter === key
                  ? "bg-accent-soft text-accent-text"
                  : "text-muted hover:text-fg-soft"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="max-h-[560px] overflow-auto">
        {filtered.length === 0 ? (
          filter === "all" ? (
            <div data-testid="dashboard-conv-empty" className="px-5 py-12 text-center">
              <p className="text-sm font-semibold text-fg-soft">No conversations yet.</p>
              <p className="mx-auto mt-1.5 max-w-sm text-[13px] leading-relaxed text-muted">
                Hit <span className="font-semibold text-fg-soft">+ New message</span> to paste
                a recruiter email, or connect Gmail in{" "}
                <Link
                  href="/settings"
                  className="font-semibold text-accent-text hover:underline"
                >
                  Settings
                </Link>{" "}
                to import your history.
              </p>
            </div>
          ) : (
            <p className="px-5 py-12 text-center text-sm text-muted">
              No conversations match this filter.
            </p>
          )
        ) : (
          <ul className="divide-y divide-line">
            {filtered.map((c) => (
              <li key={c.id}>
                <Link
                  href={`/conversations/${c.id}`}
                  data-testid="dashboard-conv-row"
                  className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-inset"
                >
                  <span
                    aria-hidden="true"
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-white/10 bg-[linear-gradient(140deg,rgba(124,92,255,0.42),rgba(91,77,190,0.55))] text-[12px] font-bold text-[#edeafb]"
                  >
                    {initials(c.hiringCompany)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-semibold text-fg">
                      {c.hiringCompany ?? "Unknown company"}
                    </div>
                    {c.roleTitle ? (
                      <div className="truncate text-xs text-muted">{c.roleTitle}</div>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 items-center gap-2.5">
                    {c.needsResponse ? (
                      <span className="hidden items-center rounded-full bg-bad-soft px-2 py-0.5 text-[10.5px] font-bold uppercase tracking-[0.3px] text-bad sm:inline-flex">
                        Needs reply
                      </span>
                    ) : (
                      <span className="hidden rounded-full bg-glass px-2 py-0.5 text-[11px] font-semibold text-muted ring-1 ring-inset ring-line sm:inline">
                        {stageLabels[c.stage]}
                      </span>
                    )}
                    {c.goalFit ? (
                      <span
                        aria-hidden="true"
                        title={c.goalFit}
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ background: fitColor[c.goalFit] }}
                      />
                    ) : null}
                    <span className="w-[52px] shrink-0 text-right text-xs text-muted">
                      {formatUpdated(c.date)}
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="border-t border-line px-5 py-3">
        <Link
          href="/conversations"
          data-testid="dashboard-conv-see-all"
          className="text-sm font-medium text-accent-text transition-colors hover:text-accent hover:underline"
        >
          See all conversations &rarr;
        </Link>
      </div>
    </section>
  );
}
