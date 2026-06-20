// Small presentational helpers for the dashboard's needs-reply table. The
// dashboard owns these so it does not depend on features/tracking internals.

import type { DashboardStage, NeedsReplyItem } from "../types/dashboard.types";

const stageLabels: Record<DashboardStage, string> = {
  new: "New",
  researching: "Researching",
  replied: "Replied",
  in_conversation: "In conversation",
  interview: "Interview",
  offer: "Offer",
  closed: "Closed",
};

/** Human label for a pipeline stage. */
export function formatStage(stage: DashboardStage): string {
  return stageLabels[stage];
}

/** The recruiter name when known, otherwise the channel (e.g. "email"). */
export function recruiterOrChannel(item: Pick<NeedsReplyItem, "recruiterName" | "channel">): string {
  return item.recruiterName ?? item.channel;
}

/** Render an ISO timestamp as a short date; falls back to the raw value if unparseable. */
export function formatUpdated(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}
