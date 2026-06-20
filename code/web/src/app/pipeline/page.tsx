import { redirect } from "next/navigation";

type SearchParams = Record<string, string | string[] | undefined>;

/**
 * The pipeline list now lives at `/conversations` — there is a single list page.
 * This old route permanently redirects there, preserving any query string so
 * bookmarked filtered `/pipeline?…` links keep working.
 */
export default async function PipelineRedirect({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const params = await searchParams;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (typeof value === "string") query.set(key, value);
    else if (Array.isArray(value) && value[0]) query.set(key, value[0]);
  }
  const qs = query.toString();
  redirect(qs.length > 0 ? `/conversations?${qs}` : "/conversations");
}
