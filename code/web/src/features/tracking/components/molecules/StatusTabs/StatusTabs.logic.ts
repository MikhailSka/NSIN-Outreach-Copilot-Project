import type { ConversationStatus } from "../../../types/tracking.types";

/** The three friendly status tabs over the `status` filter. "all" clears it. */
export type StatusTabKey = "all" | "open" | "closed";

export interface StatusTab {
  key: StatusTabKey;
  label: string;
  /** The `status` query value this tab sets, or undefined for "All" (no filter). */
  status?: ConversationStatus;
}

/** Tab definitions in display order: All · Active (open) · Closed (archived). */
export const statusTabs: StatusTab[] = [
  { key: "all", label: "All" },
  { key: "open", label: "Active", status: "open" },
  { key: "closed", label: "Closed", status: "closed" },
];

/**
 * Which tab is active given the current `status` query value. An absent (or any
 * non-open/closed, e.g. "snoozed") status falls back to "all" so the bar always
 * highlights exactly one tab.
 */
export function activeStatusTab(status: string | undefined): StatusTabKey {
  if (status === "open") return "open";
  if (status === "closed") return "closed";
  return "all";
}

/**
 * Build the href for a tab: set/clear the `status` param on top of the current
 * filters, drop `page` (a tab switch returns to the first page), and target
 * `basePath`. Preserves every other filter (stage, channel, company, …).
 */
export function tabHref(
  basePath: string,
  query: Record<string, string>,
  tab: StatusTab,
): string {
  const params = new URLSearchParams(query);
  if (tab.status) params.set("status", tab.status);
  else params.delete("status");
  params.delete("page");
  const qs = params.toString();
  return qs.length > 0 ? `${basePath}?${qs}` : basePath;
}
