// Public API of the dashboard feature. The home route imports the query + the
// organisms from here. The dashboard composes backend reads itself; it does not
// import other features' internals (only the shared intake entry point, surfaced
// through that feature's own barrel inside NeedsReplyTable).
export { getDashboardData } from "./api/dashboard.queries";
export { SetupBanner } from "./components/organisms/SetupBanner";
export { NeedsReplyTable } from "./components/organisms/NeedsReplyTable";
export { StatsStrip } from "./components/organisms/StatsStrip";
export { SuggestedReplyHero } from "./components/organisms/SuggestedReplyHero";
export { ConversationsPreview } from "./components/organisms/ConversationsPreview";
export { GoalFitBreakdown } from "./components/organisms/GoalFitBreakdown";
export type { DashboardData } from "./types/dashboard.types";
