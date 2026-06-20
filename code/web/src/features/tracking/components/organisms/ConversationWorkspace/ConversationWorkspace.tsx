import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Card } from "@/shared/components/ui/Card";
import { needsReplyTone, stageTone } from "@/shared/lib/badge-tones";

import { AnalysisStatusBadge } from "../../atoms/AnalysisStatusBadge";
import { GoalFitBadge } from "../../atoms/GoalFitBadge";
import { AnalysisStatusWatcher } from "../../molecules/AnalysisStatusWatcher";
import { AnalyzeControl } from "../../molecules/AnalyzeControl";
import { ArchiveButton } from "../../molecules/ArchiveButton";
import { BriefPanel } from "../../molecules/BriefPanel";
import { ConversationControls } from "../../molecules/ConversationControls";
import { DeleteConversation } from "../../molecules/DeleteConversation";
import { ExtractionPanel } from "../../molecules/ExtractionPanel";
import { NotesPanel } from "../../molecules/NotesPanel";
import { StageHistoryPanel } from "../../molecules/StageHistoryPanel";
import { ThreadSection } from "../../molecules/ThreadSection";
import { AiEditPanel } from "../AiEditPanel";
import { humanize, stageLabels } from "../../../lib/labels";
import { formatEventDate, latestEventDate } from "../../../lib/dates";
import type {
  Brief,
  ConversationDetail as ConversationDetailModel,
  Extraction,
  Flag,
  Note,
} from "../../../types/tracking.types";

interface ConversationWorkspaceProps {
  detail: ConversationDetailModel;
  extraction: Extraction | null;
  brief: Brief | null;
  /**
   * The interactive draft-review surface, composed by the route (the drafting
   * feature owns it). Passed as a slot so tracking does not import another
   * feature.
   */
  draftSlot: ReactNode;
  flags: Flag[];
  notes: Note[];
}

/** Pick the goal-fit verdict (if any) from the conversation's flags. */
function goalFitFrom(flags: Flag[]): Flag["verdict"] | null {
  return flags.find((flag) => flag.type === "goal_fit")?.verdict ?? null;
}

/**
 * The conversation workspace (FR-05/06/07/08/09/10/15). A single, top-to-bottom
 * column: header → analysis control → suggested reply (the focal point) → fit &
 * flags → company & role brief → extracted details → thread → manage → stage
 * history. A server component composing client molecules; every action is a
 * Server Action.
 */
export function ConversationWorkspace({
  detail,
  extraction,
  brief,
  draftSlot,
  flags,
  notes,
}: ConversationWorkspaceProps) {
  const { conversation } = detail;
  // Header company: the curated override, else the AI's hiring (client) company, else
  // the recruiter/agency org (e.g. "Exadel" for an agency lead with no named client) —
  // mirrors the list's effective-company fallback so the header never shows a bare
  // "Unknown company" when the extraction did find one.
  const company =
    conversation.hiringCompany ??
    extraction?.hiringCompany ??
    extraction?.recruiterCompany ??
    "Unknown company";
  const goalFit = goalFitFrom(flags);
  // The conversation's real event date (FR-09): the latest message's sent_at,
  // falling back to when the conversation was created if the thread is empty.
  const eventDate = formatEventDate(
    latestEventDate(detail.messages) ?? conversation.createdAt,
  );

  return (
    <div data-testid="conversation-workspace" className="space-y-5">
      {/* Live-update the page while the background pipeline runs (ADR-006). Mounted
          only while analyzing; persisted status already shows on any load. */}
      <AnalysisStatusWatcher
        ids={conversation.analysisStatus === "analyzing" ? [conversation.id] : []}
      />

      <Link
        href="/conversations"
        data-testid="conversation-back"
        className="inline-flex items-center gap-1 text-sm font-medium text-muted transition-colors hover:text-accent-text"
      >
        &larr; Back to conversations
      </Link>

      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1
            data-testid="workspace-company"
            className="text-2xl font-semibold tracking-tight text-fg"
          >
            {company}
          </h1>
          {conversation.needsResponse ? (
            <Badge tone={needsReplyTone} data-testid="conversation-needs-response">
              Needs reply
            </Badge>
          ) : null}
          {goalFit ? <GoalFitBadge verdict={goalFit} /> : null}
          <AnalysisStatusBadge
            status={conversation.analysisStatus}
            data-testid="conversation-analysis-status"
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
          {conversation.roleTitle ? <span>{conversation.roleTitle}</span> : null}
          {conversation.roleTitle && extraction?.recruiterName ? (
            <span aria-hidden="true">·</span>
          ) : null}
          {extraction?.recruiterName ? <span>{extraction.recruiterName}</span> : null}
          <span aria-hidden="true">·</span>
          <span>{humanize(conversation.channel)}</span>
          <span aria-hidden="true">·</span>
          <Badge tone={stageTone(conversation.stage)} data-testid="conversation-stage">
            {stageLabels[conversation.stage]}
          </Badge>
          {eventDate ? (
            <>
              <span aria-hidden="true">·</span>
              <span data-testid="conversation-event-date">{eventDate}</span>
            </>
          ) : null}
        </div>
      </header>

      {/* Analysis control bar — prominent, at the top of the workspace. */}
      <section className="glass rounded-[18px] p-4">
        <AnalyzeControl
          conversationId={conversation.id}
          hasExtraction={extraction !== null}
          isAnalyzing={conversation.analysisStatus === "analyzing"}
        />
      </section>

      {/* Suggested reply — the visual focal point (UI-kit `.hero-ai`): an 18px
          violet-glass card with a violet accent-grad header band, the `.ai-tag`
          pill, and a soft violet glow. */}
      <section className="glass overflow-hidden rounded-[18px] border-line-strong shadow-[0_24px_60px_-28px_rgba(124,92,255,0.55)]">
        <div className="flex items-center gap-2.5 border-b border-line bg-[linear-gradient(150deg,rgba(124,92,255,0.22),rgba(171,159,242,0.05)_70%)] px-5 py-4">
          <span
            aria-hidden="true"
            className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-[9px] accent-grad text-white shadow-[0_6px_18px_-6px_rgba(124,92,255,0.7)]"
          >
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" />
            </svg>
          </span>
          <h2 className="text-[15px] font-bold tracking-[-0.1px] text-fg">Suggested reply</h2>
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full accent-grad px-3 py-[5px] text-[11.5px] font-bold tracking-[0.3px] text-white shadow-[0_6px_18px_-6px_rgba(124,92,255,0.7)]">
            AI draft
          </span>
        </div>
        <div className="p-5">{draftSlot}</div>
      </section>

      <Card title="Notes">
        <NotesPanel
          conversationId={conversation.id}
          notes={notes}
          goalFit={goalFit}
        />
      </Card>

      <Card title="Company & role brief">
        <BriefPanel conversationId={conversation.id} brief={brief} />
      </Card>

      <Card title="Extracted details">
        <ExtractionPanel conversationId={conversation.id} extraction={extraction} />
      </Card>

      <Card title="AI-assisted edit">
        <AiEditPanel conversationId={conversation.id} />
      </Card>

      <Card title="Thread">
        <ThreadSection conversationId={conversation.id} messages={detail.messages} />
      </Card>

      <Card title="Manage">
        <div className="space-y-6">
          <ConversationControls conversation={conversation} />
          <div className="border-t border-line pt-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">
              Archive
            </p>
            <ArchiveButton conversationId={conversation.id} />
          </div>
          <div className="border-t border-line pt-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-bad">
              Danger zone
            </p>
            <DeleteConversation conversationId={conversation.id} />
          </div>
        </div>
      </Card>

      <Card title="Stage history">
        <StageHistoryPanel events={detail.stageEvents} />
      </Card>
    </div>
  );
}
