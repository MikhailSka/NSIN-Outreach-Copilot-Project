import Link from "next/link";

import { Badge } from "@/shared/components/ui/Badge";
import { channelTone, stageTone } from "@/shared/lib/badge-tones";

import { AnalysisStatusBadge } from "../../atoms/AnalysisStatusBadge";
import { Avatar } from "../../atoms/Avatar";
import { GoalFitBadge } from "../../atoms/GoalFitBadge";
import { formatEventDate } from "../../../lib/dates";
import { humanize, initials } from "../../../lib/labels";
import type { ConversationListItem } from "../../../types/tracking.types";

interface ConversationRowProps {
  item: ConversationListItem;
}

/** Goal-fit verdict → the kit's 12px status-dot colour (good/maybe/low). */
const fitDot: Record<string, string> = {
  on_target: "bg-good shadow-[0_0_0_3px_var(--color-good-soft)]",
  below_target: "bg-warn shadow-[0_0_0_3px_var(--color-warn-soft)]",
  off_target: "bg-muted-soft shadow-[0_0_0_3px_var(--color-inset)]",
};

/** One pipeline list row (FR-12): company/role/summary + channel, stage, needs-response and goal-fit cues. Links to the detail route. */
export function ConversationRow({ item }: ConversationRowProps) {
  const company = item.hiringCompany ?? "Unknown company";
  // Show the conversation's real event date (FR-09): the latest message's sent_at,
  // the value the list is ordered by. Falls back to the row's update time only when
  // the API hasn't sent the event date.
  const eventDate = formatEventDate(item.lastMessageAt ?? item.updatedAt);

  return (
    <Link
      href={`/conversations/${item.id}`}
      data-testid="conversation-row"
      className="group glass glass-hover relative grid grid-cols-[44px_minmax(0,1fr)_auto] items-center gap-4 overflow-hidden rounded-[14px] px-4 py-3.5 transition-all before:absolute before:inset-y-0 before:left-0 before:w-[3px] before:origin-center before:scale-y-0 before:bg-accent before:transition-transform hover:before:scale-y-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
    >
      <Avatar label={initials(company)} size="md" />

      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-[15px] font-bold text-fg">{company}</span>
          <AnalysisStatusBadge
            status={item.analysisStatus}
            data-testid="conversation-row-analysis-status"
          />
        </div>
        {item.roleTitle ? (
          <p className="truncate text-[13px] text-muted">{item.roleTitle}</p>
        ) : null}
        {item.summary ? (
          <p className="mt-1 line-clamp-2 text-sm text-muted-soft">{item.summary}</p>
        ) : null}
      </div>

      <div className="flex shrink-0 items-center gap-3 justify-self-end">
        {item.needsResponse ? (
          <span
            data-testid="conversation-row-needs-response"
            title="Needs a response"
            className="inline-flex items-center gap-1.5 rounded-full border border-[rgba(244,63,94,0.4)] bg-bad-soft px-2.5 py-1 text-[11px] font-bold uppercase tracking-[0.4px] text-bad shadow-[0_0_14px_-4px_rgba(244,63,94,0.5)]"
          >
            Needs reply
          </span>
        ) : null}
        <Badge tone={stageTone(item.stage)} data-testid="conversation-row-stage">
          {humanize(item.stage)}
        </Badge>
        <Badge tone={channelTone(item.channel)} data-testid="conversation-row-channel">
          {item.channel}
        </Badge>
        {item.goalFit ? (
          <span className="inline-flex items-center gap-1.5" title={`Goal fit: ${humanize(item.goalFit)}`}>
            <span
              aria-hidden="true"
              className={`h-3 w-3 shrink-0 rounded-full ${fitDot[item.goalFit] ?? "bg-muted-soft"}`}
            />
            <GoalFitBadge verdict={item.goalFit} data-testid="conversation-row-goal-fit" />
          </span>
        ) : null}
        {eventDate ? (
          <span
            data-testid="conversation-row-date"
            className="whitespace-nowrap text-[12.5px] font-semibold text-muted"
            title="Latest activity"
          >
            {eventDate}
          </span>
        ) : null}
      </div>
    </Link>
  );
}
