import { redirect } from "next/navigation";

/**
 * The conversation detail page now lives at `/conversations/[id]`. This old
 * route permanently redirects there so there is a single detail page and any
 * bookmarked `/pipeline/{id}` links keep working.
 */
export default async function PipelineDetailRedirect({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/conversations/${id}`);
}
