import { FetchMoreModal, PageActions } from "@/features/intake";
import { getSettings } from "@/features/settings";
import {
  FilterControls,
  listConversations,
  PipelineList,
  StatusTabs,
  type ConversationFilters,
} from "@/features/tracking";
import { PageHeading } from "@/shared/components/PageHeading";

export const metadata = {
  title: "Conversations · Outreach Copilot",
};

type SearchParams = Record<string, string | string[] | undefined>;

/** Read a single-valued query param, ignoring repeated/array values. */
function one(params: SearchParams, key: string): string | undefined {
  const value = params[key];
  return Array.isArray(value) ? value[0] : value;
}

/** Build the typed filter set the list query expects from raw search params. */
function toFilters(params: SearchParams): ConversationFilters {
  const pageRaw = one(params, "page");
  const page = pageRaw ? Number.parseInt(pageRaw, 10) : 1;
  return {
    stage: one(params, "stage") as ConversationFilters["stage"],
    company: one(params, "company"),
    channel: one(params, "channel") as ConversationFilters["channel"],
    status: one(params, "status") as ConversationFilters["status"],
    direction: one(params, "direction") as ConversationFilters["direction"],
    goalFit: one(params, "goal_fit") as ConversationFilters["goalFit"],
    needsResponse: one(params, "needs_response") === "true" ? true : undefined,
    page: Number.isFinite(page) && page > 0 ? page : 1,
    pageSize: 10,
  };
}

/**
 * The active query record (minus `page`) so pagination links keep every filter,
 * including `status`. Used by PipelineList's Prev/Next links.
 */
function filterQuery(params: SearchParams): Record<string, string> {
  const keys = ["stage", "company", "channel", "status", "direction", "goal_fit", "needs_response"];
  const query: Record<string, string> = {};
  for (const key of keys) {
    const value = one(params, key);
    if (value) query[key] = value;
  }
  return query;
}

/**
 * The query record the status tabs build on (every filter except `status` and
 * `page`) — each tab sets/clears `status` itself, so it must not be carried over.
 */
function tabQuery(params: SearchParams): Record<string, string> {
  const query = filterQuery(params);
  delete query.status;
  return query;
}

/**
 * The single Conversations list page (FR-12). Reads filters from `searchParams`,
 * fetches the needs-response-first page from the API, and composes the status
 * tabs over the reusable pipeline list. The tabs own the `status` filter; the
 * filter bar hides its own status select so the two never disagree.
 */
export default async function ConversationsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const filters = toFilters(params);
  const paged = await listConversations(filters);

  let gmailConnected = false;
  let gmailBackfilled = false;
  try {
    const settings = await getSettings();
    gmailConnected = settings.gmailConnected;
    gmailBackfilled = settings.gmailBackfilled;
  } catch {
    // Fail-soft: the list still renders without the Gmail actions.
  }

  return (
    <main
      data-testid="conversations"
      className="mx-auto max-w-5xl px-6 py-8 md:px-10 md:py-10"
    >
      <div className="flex items-start justify-between gap-4">
        <PageHeading
          title="Conversations"
          description="Every tracked conversation — needs-response first."
        />
        <PageActions gmailConnected={gmailConnected} gmailBackfilled={gmailBackfilled} />
      </div>

      {/* Gmail connected but never backfilled → prominent one-time history-import notice. */}
      {gmailConnected && !gmailBackfilled ? (
        <div className="mt-6">
          <FetchMoreModal mode="first-sync" variant="banner" />
        </div>
      ) : null}

      <div className="mt-6 space-y-5">
        <FilterControls
          basePath="/conversations"
          tabs={<StatusTabs status={filters.status} query={tabQuery(params)} />}
        />
        <PipelineList
          items={paged.items}
          total={paged.total}
          page={paged.page}
          pageSize={paged.pageSize}
          query={filterQuery(params)}
          basePath="/conversations"
        />
      </div>
    </main>
  );
}
