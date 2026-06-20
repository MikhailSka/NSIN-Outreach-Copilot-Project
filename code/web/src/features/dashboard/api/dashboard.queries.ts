import { apiUrl } from "@/shared/lib/api";

import { isModelConfigured, isProfileComplete, pendingSetupTasks } from "../lib/setup";
import { reachedOutThisMonth } from "../lib/stats";
import type {
  DashboardConversation,
  DashboardData,
  DashboardGoalFit,
  DashboardStats,
  DashboardStatus,
  DashboardTopReply,
  GoalFitCounts,
  NeedsReplyItem,
  VolumePoint,
} from "../types/dashboard.types";

// --- Backend DTOs (snake_case, only the fields the dashboard reads) ------------

interface DocumentDto {
  id: string;
}

interface GoalsDto {
  target_roles: string[];
}

interface ConversationListItemDto {
  id: string;
  hiring_company: string | null;
  role_title: string | null;
  channel: NeedsReplyItem["channel"];
  recruiter_name?: string | null;
  stage: NeedsReplyItem["stage"];
  status?: DashboardStatus;
  needs_response?: boolean;
  goal_fit?: DashboardGoalFit | null;
  summary?: string | null;
  updated_at: string;
  last_message_at?: string | null;
}

interface PagedConversationsDto {
  items: ConversationListItemDto[];
  total: number;
}

interface VolumePointDto {
  date: string;
  count: number;
}

interface TimeSavedDto {
  minutes_saved: number;
}

interface AnalyticsDto {
  total_conversations: number;
  volume_over_time: VolumePointDto[];
  time_saved: TimeSavedDto;
}

interface SettingsDto {
  llm_provider: string;
  gmail_connected: boolean;
  gmail_backfilled: boolean;
}

/** `GET /conversations/{id}/draft` — only the body fields the suggested-reply hero reads. */
interface DraftPreviewDto {
  body: string;
  edited_body: string | null;
}

// --- Fetch helpers -------------------------------------------------------------

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(apiUrl(path), { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load ${path} (${res.status})`);
  }
  return (await res.json()) as T;
}

function mapNeedsReply(dto: ConversationListItemDto): NeedsReplyItem {
  return {
    id: dto.id,
    hiringCompany: dto.hiring_company,
    roleTitle: dto.role_title,
    channel: dto.channel,
    recruiterName: dto.recruiter_name ?? null,
    stage: dto.stage,
    updatedAt: dto.updated_at,
  };
}

function mapConversation(dto: ConversationListItemDto): DashboardConversation {
  return {
    id: dto.id,
    hiringCompany: dto.hiring_company,
    roleTitle: dto.role_title,
    channel: dto.channel,
    stage: dto.stage,
    status: dto.status ?? "open",
    needsResponse: dto.needs_response ?? false,
    goalFit: dto.goal_fit ?? null,
    summary: dto.summary ?? null,
    date: dto.last_message_at ?? dto.updated_at,
  };
}

function countGoalFit(items: DashboardConversation[]): GoalFitCounts {
  const counts: GoalFitCounts = { good: 0, maybe: 0, low: 0 };
  for (const item of items) {
    if (item.goalFit === "on_target") counts.good += 1;
    else if (item.goalFit === "below_target") counts.maybe += 1;
    else if (item.goalFit === "off_target") counts.low += 1;
  }
  return counts;
}

function mapVolume(dto: VolumePointDto): VolumePoint {
  return { date: dto.date, count: dto.count };
}

/**
 * Best-effort read of a conversation's current draft body (the user's edit when
 * present, else the generated body). Returns null on 404 / any failure so the
 * dashboard hero degrades to a "no draft yet" state instead of failing the page.
 */
async function getDraftBody(conversationId: string): Promise<string | null> {
  try {
    const res = await fetch(apiUrl(`/conversations/${conversationId}/draft`), {
      cache: "no-store",
    });
    if (!res.ok) return null;
    const dto = (await res.json()) as DraftPreviewDto;
    return (dto.edited_body ?? dto.body)?.trim() || null;
  } catch {
    return null;
  }
}

// --- Public composition read ---------------------------------------------------

/**
 * Assemble everything the dashboard route needs in one server-side read. Fans
 * out to the live backend (documents, goals, analytics, and a few conversation
 * queries) in parallel, then derives the setup flag, the needs-reply rows, and
 * the four headline stats.
 */
export async function getDashboardData(): Promise<DashboardData> {
  const [documents, goals, analytics, needsReplyPage, openPage, settings] =
    await Promise.all([
      getJson<DocumentDto[]>("/documents"),
      getJson<GoalsDto>("/goals"),
      getJson<AnalyticsDto>("/analytics"),
      getJson<PagedConversationsDto>("/conversations?needs_response=true&page_size=10"),
      getJson<PagedConversationsDto>("/conversations?status=open&page_size=50"),
      getJson<SettingsDto>("/settings"),
    ]);

  const volume = analytics.volume_over_time.map(mapVolume);

  const stats: DashboardStats = {
    needsReply: needsReplyPage.total,
    activeConversations: openPage.total,
    reachedOutThisMonth: reachedOutThisMonth(volume, new Date()),
    minutesSaved: analytics.time_saved.minutes_saved,
  };

  const setupTasks = pendingSetupTasks({
    profileComplete: isProfileComplete(documents.length, goals.target_roles),
    modelConfigured: isModelConfigured(settings.llm_provider),
    gmailConnected: settings.gmail_connected,
  });

  const needsReply = needsReplyPage.items.map(mapNeedsReply);
  // Surface the first needs-reply conversation that already has a draft (so the
  // hero shows a real reply when one exists); fall back to the top item otherwise.
  const candidates = needsReply.slice(0, 5);
  const draftBodies = await Promise.all(candidates.map((c) => getDraftBody(c.id)));
  const withDraft = draftBodies.findIndex((body) => body !== null);
  const pick = withDraft >= 0 ? withDraft : 0;
  const top = needsReply[pick];
  const topReply: DashboardTopReply | null = top
    ? {
        conversationId: top.id,
        hiringCompany: top.hiringCompany,
        roleTitle: top.roleTitle,
        recruiterName: top.recruiterName,
        channel: top.channel,
        draftBody: draftBodies[pick] ?? null,
      }
    : null;

  const conversations = openPage.items.map(mapConversation);
  const goalFit = countGoalFit(conversations);

  return {
    setupTasks,
    needsReply,
    topReply,
    conversations,
    activeTotal: openPage.total,
    goalFit,
    stats,
    gmail: {
      connected: settings.gmail_connected,
      backfilled: settings.gmail_backfilled,
    },
  };
}
