import { notFound } from "next/navigation";

import { DraftReview, getDraft } from "@/features/drafting";
import {
  ConversationWorkspace,
  getBrief,
  getConversationDetail,
  getExtraction,
  getFlags,
  getNotes,
} from "@/features/tracking";

export const metadata = {
  title: "Conversation · Outreach Copilot",
};

export default async function ConversationDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  // Fan out the reads; the detail decides whether the conversation exists at all.
  const [detail, extraction, brief, draft, flags, notes] = await Promise.all([
    getConversationDetail(id),
    getExtraction(id),
    getBrief(id),
    getDraft(id),
    getFlags(id),
    getNotes(id),
  ]);

  if (detail === null) {
    notFound();
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-8 md:px-10 md:py-10">
      <ConversationWorkspace
        detail={detail}
        extraction={extraction}
        brief={brief}
        draftSlot={<DraftReview key={draft?.id ?? "no-draft"} conversationId={id} draft={draft} />}
        flags={flags}
        notes={notes}
      />
    </main>
  );
}
