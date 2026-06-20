import { PageHeading } from "@/shared/components/PageHeading";
import { AnalyticsDashboard, getAnalytics } from "@/features/analytics";

export const metadata = {
  title: "Analytics · Outreach Copilot",
};

type SearchParams = Record<string, string | string[] | undefined>;

/** Read a single-valued query param, ignoring repeated/array values. */
function one(params: SearchParams, key: string): string | undefined {
  const value = params[key];
  return Array.isArray(value) ? value[0] : value;
}

export default async function AnalyticsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const data = await getAnalytics(one(params, "date_from"), one(params, "date_to"));

  return (
    <main className="mx-auto max-w-5xl px-6 py-8 md:px-10 md:py-10">
      <PageHeading
        title="Analytics"
        description="Your outreach at a glance — funnel, response rate, and time the Copilot spent on research and drafting."
      />
      <AnalyticsDashboard data={data} />
    </main>
  );
}
