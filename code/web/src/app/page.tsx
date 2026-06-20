import {
  ConversationsPreview,
  getDashboardData,
  GoalFitBreakdown,
  SetupBanner,
  StatsStrip,
  SuggestedReplyHero,
} from "@/features/dashboard";
import { FetchMoreModal, PageActions } from "@/features/intake";

export const metadata = {
  title: "Dashboard · Outreach Copilot",
};

/** How many active conversations the dashboard previews (the full, paginated list is /conversations). */
const PREVIEW_LIMIT = 10;

export default async function DashboardPage() {
  const { setupTasks, topReply, conversations, activeTotal, goalFit, stats, gmail } =
    await getDashboardData();

  return (
    <main
      data-testid="dashboard"
      className="mx-auto max-w-7xl space-y-8 px-6 py-8 md:px-10 md:py-10"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">Dashboard</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-muted">
            Your inbound recruiter outreach at a glance.
          </p>
        </div>
        <PageActions gmailConnected={gmail.connected} gmailBackfilled={gmail.backfilled} />
      </div>

      {setupTasks.length > 0 || (gmail.connected && !gmail.backfilled) ? (
        <div className="space-y-3">
          {setupTasks.map((task) => (
            <SetupBanner
              key={task.id}
              testId={`setup-banner-${task.id}`}
              title={task.title}
              description={task.description}
              ctaHref={task.ctaHref}
              ctaLabel={task.ctaLabel}
            />
          ))}
          {/* Gmail connected but never backfilled → a prominent "import your history"
              notice, not just the small header button (so the catch-up import is obvious). */}
          {gmail.connected && !gmail.backfilled ? (
            <FetchMoreModal mode="first-sync" variant="banner" />
          ) : null}
        </div>
      ) : null}

      <StatsStrip stats={stats} />

      {/* Prototype main grid: Conversations preview (left) + Suggested-reply & Goal-fit (right). */}
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <ConversationsPreview
            conversations={conversations.slice(0, PREVIEW_LIMIT)}
            activeTotal={activeTotal}
          />
        </div>
        <div className="space-y-6">
          {topReply ? <SuggestedReplyHero topReply={topReply} /> : null}
          <GoalFitBreakdown counts={goalFit} />
        </div>
      </div>
    </main>
  );
}
