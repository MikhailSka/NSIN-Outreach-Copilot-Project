import Link from "next/link";

import { GenerateDraftButton } from "@/features/drafting";
import { SparkIcon } from "@/shared/components/icons/NavIcons";

import type { DashboardTopReply } from "../../../types/dashboard.types";

/** Up-to-two-letter initials for the company avatar (e.g. "Bank Millennium" → "BM"). */
function initials(company: string | null): string {
  const name = (company ?? "?").trim();
  if (!name) return "?";
  const words = name.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return (words[0]![0]! + words[1]![0]!).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

const channelLabel: Record<DashboardTopReply["channel"], string> = {
  email: "email",
  linkedin: "LinkedIn",
  other: "message",
};

interface SuggestedReplyHeroProps {
  topReply: DashboardTopReply;
}

/**
 * The dashboard's AI "Suggested reply" hero (the UI-kit `.ai-card` / prototype
 * `hero-ai`): the single top needs-reply conversation surfaced with its locally
 * drafted reply inline, so the owner can jump straight to reviewing or sending.
 * Falls back to a "no draft yet" note when the conversation hasn't been drafted.
 */
export function SuggestedReplyHero({ topReply }: SuggestedReplyHeroProps) {
  const { conversationId, hiringCompany, roleTitle, recruiterName, channel, draftBody } =
    topReply;
  const href = `/conversations/${conversationId}`;
  const company = hiringCompany ?? "Unknown company";

  return (
    <section
      data-testid="suggested-reply-hero"
      className="glass overflow-hidden rounded-[18px] shadow-[0_24px_60px_-28px_rgba(124,92,255,0.5)]"
    >
      {/* Violet-tinted hero header */}
      <div className="border-b border-line bg-[linear-gradient(150deg,rgba(124,92,255,0.20),rgba(171,159,242,0.04)_70%)] px-5 py-4">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="accent-grad inline-flex items-center gap-1.5 rounded-full px-3 py-[5px] text-[11.5px] font-bold tracking-[0.3px] text-white shadow-[0_6px_18px_-6px_rgba(124,92,255,0.7)]">
            <SparkIcon width={14} height={14} />
            AI draft
          </span>
          <h2 className="text-[15px] font-bold tracking-[-0.1px] text-fg">Suggested reply</h2>
        </div>
        <p className="mt-1.5 text-[13px] text-muted">
          Ready for{" "}
          <span className="font-semibold text-fg-soft">
            {company}
            {roleTitle ? ` · ${roleTitle}` : ""}
          </span>
        </p>
      </div>

      {/* Body */}
      <div className="space-y-4 p-5">
        <div className="flex items-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-full border border-white/10 bg-[linear-gradient(140deg,rgba(124,92,255,0.42),rgba(91,77,190,0.55))] text-[13px] font-bold text-[#edeafb] shadow-[inset_0_1px_0_rgba(255,255,255,0.16)]"
          >
            {initials(hiringCompany)}
          </span>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-fg">
              {recruiterName ?? company}
            </div>
            <div className="truncate text-xs text-muted">
              {recruiterName ? "Recruiter · " : ""}via {channelLabel[channel]}
            </div>
          </div>
        </div>

        {draftBody ? (
          <div
            data-testid="suggested-reply-body"
            className="whitespace-pre-line rounded-[14px] border border-line bg-inset p-4 text-sm leading-relaxed text-fg-soft"
          >
            {draftBody}
          </div>
        ) : (
          <div
            data-testid="suggested-reply-empty"
            className="rounded-[14px] border border-dashed border-line-strong bg-inset p-4 text-sm text-muted"
          >
            No draft yet — generate a reply, or open the conversation.
          </div>
        )}

        <div className="flex items-start gap-2.5">
          {draftBody ? (
            <>
              <Link
                href={href}
                data-testid="suggested-reply-review"
                className="inline-flex flex-1 min-w-0 items-center justify-center gap-2 whitespace-nowrap rounded-full border border-line-strong bg-glass px-4 py-2.5 text-sm font-semibold text-fg-soft transition-colors hover:border-[color:var(--color-accent-soft-2)] hover:bg-surface-2 hover:text-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-[15px] w-[15px]"
                >
                  <path d="M12 20h9" />
                  <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" />
                </svg>
                Review &amp; edit
              </Link>
              <Link
                href={href}
                data-testid="suggested-reply-open"
                className="accent-grad relative inline-flex flex-1 min-w-0 items-center justify-center gap-2 overflow-hidden whitespace-nowrap rounded-full px-[18px] py-2.5 text-sm font-semibold text-white shadow-[var(--shadow-accent)] transition-[filter,box-shadow] hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-[15px] w-[15px]"
                >
                  <path d="M22 2L11 13" />
                  <path d="M22 2l-7 20-4-9-9-4z" />
                </svg>
                Open to send
              </Link>
            </>
          ) : (
            <>
              <GenerateDraftButton conversationId={conversationId} className="flex-1" />
              <Link
                href={href}
                data-testid="suggested-reply-open"
                className="inline-flex flex-1 min-w-0 items-center justify-center gap-2 whitespace-nowrap rounded-full border border-line-strong bg-glass px-4 py-2.5 text-sm font-semibold text-fg-soft transition-colors hover:border-[color:var(--color-accent-soft-2)] hover:bg-surface-2 hover:text-accent-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-[15px] w-[15px]"
                >
                  <path d="M5 12h14M13 6l6 6-6 6" />
                </svg>
                Open
              </Link>
            </>
          )}
        </div>

        <p className="flex items-center gap-1.5 text-xs text-muted-soft">
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-[13px] w-[13px] shrink-0"
          >
            <circle cx="12" cy="12" r="9" />
            <path d="M12 16v-4M12 8h.01" />
          </svg>
          Drafted locally · review before sending
        </p>
      </div>
    </section>
  );
}
