import Link from "next/link";
import type { ReactNode } from "react";

import { NewConversationButton } from "@/features/intake";

import type { NeedsReplyItem } from "../../../types/dashboard.types";
import { formatUpdated, recruiterOrChannel } from "../../../lib/format";

interface NeedsReplyTableProps {
  items: NeedsReplyItem[];
  /** Header action group; defaults to the standalone New message button. */
  actions?: ReactNode;
}

/** Up-to-two-letter initials for the company avatar (e.g. "Bank Millennium" → "BM"). */
function initials(company: string | null): string {
  const name = (company ?? "?").trim();
  if (!name) return "?";
  const words = name.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return (words[0]![0]! + words[1]![0]!).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

/** A small inbox/checkmark glyph for the all-caught-up empty state. */
function CaughtUpIcon() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M22 12h-6l-2 3h-4l-2-3H2" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11Z" />
      <path d="m9 11 2 2 4-4" />
    </svg>
  );
}

/** The 38px company avatar: a circle with the one violet-glass treatment. */
function CompanyAvatar({ company }: { company: string | null }) {
  return (
    <span
      aria-hidden="true"
      className="flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-full border border-white/10 bg-[linear-gradient(140deg,rgba(124,92,255,0.42),rgba(91,77,190,0.55))] text-[13px] font-bold text-[#edeafb] shadow-[inset_0_1px_0_rgba(255,255,255,0.16)]"
    >
      {initials(company)}
    </span>
  );
}

/**
 * The "Needs your reply" surface: a `.section-label` header (uppercase, with a rose
 * count pill) plus a New message button, then either a grid of `.nr-card`s — an 18px
 * glass card with a 3px rose left border, a 38px circle avatar, company + role, and a
 * footer pairing a "waiting" note with a "Reply →" link — or an all-caught-up empty
 * state. A "See all conversations" link sits below.
 */
export function NeedsReplyTable({ items, actions }: NeedsReplyTableProps) {
  return (
    <section className="space-y-3.5" data-testid="needs-reply">
      <div className="flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-[13px] font-bold uppercase tracking-[0.3px] text-muted-soft">
          Needs your reply
          {items.length > 0 ? (
            <span className="rounded-full bg-bad-soft px-2 py-0.5 text-[11px] font-semibold text-bad">
              {items.length} open
            </span>
          ) : null}
        </h2>
        {actions ?? <NewConversationButton />}
      </div>

      {items.length === 0 ? (
        <div
          data-testid="needs-reply-empty"
          className="glass flex flex-col items-center justify-center rounded-[18px] px-6 py-12 text-center"
        >
          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-good-soft text-good">
            <CaughtUpIcon />
          </span>
          <p className="mt-3 text-sm font-medium text-fg">All caught up</p>
          <p className="mt-1 text-sm text-muted">
            You&rsquo;re all caught up — no replies needed.
          </p>
        </div>
      ) : (
        <div
          data-testid="needs-reply-table"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          {items.map((item) => (
            <Link
              key={item.id}
              href={`/conversations/${item.id}`}
              data-testid="needs-reply-row"
              className="glass group/card relative block overflow-hidden rounded-[18px] border-l-[3px] border-l-bad px-[17px] py-[15px] transition-[transform,box-shadow,border-color] duration-150 hover:-translate-y-[3px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
            >
              <div className="flex items-center gap-[11px]">
                <CompanyAvatar company={item.hiringCompany} />
                <div className="min-w-0">
                  <div className="truncate text-[14.5px] font-bold leading-[1.2] text-fg">
                    {item.hiringCompany ?? "Unknown company"}
                  </div>
                  {item.roleTitle ? (
                    <div className="mt-0.5 max-w-[190px] truncate text-xs text-muted">
                      {item.roleTitle}
                    </div>
                  ) : null}
                </div>
              </div>
              <div className="mt-[13px] flex items-center justify-between gap-2">
                <span className="inline-flex min-w-0 items-center gap-1.5 text-[11.5px] font-semibold text-bad">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-[13px] w-[13px] shrink-0">
                    <circle cx="12" cy="12" r="9" />
                    <path d="M12 7v5l3 2" />
                  </svg>
                  <span className="truncate">
                    {recruiterOrChannel(item)} · {formatUpdated(item.updatedAt)}
                  </span>
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-accent transition-[gap] group-hover/card:gap-2">
                  Reply
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" className="h-[15px] w-[15px]">
                    <path d="M5 12h14M13 6l6 6-6 6" />
                  </svg>
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      <div>
        <Link
          href="/conversations"
          data-testid="see-all-conversations"
          className="text-sm font-medium text-accent-text hover:text-accent hover:underline"
        >
          See all conversations &rarr;
        </Link>
      </div>
    </section>
  );
}
