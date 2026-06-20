import { apiUrl } from "@/shared/lib/api";

import type {
  AnalysisStatus,
  Brief,
  Conversation,
  ConversationDetail,
  ConversationFilters,
  ConversationListItem,
  Extraction,
  Flag,
  Message,
  Note,
  PagedConversations,
  StageEvent,
} from "../types/tracking.types";

/** Normalize an unknown wire value to a known AnalysisStatus, defaulting to "ready". */
function toAnalysisStatus(value: string | null | undefined): AnalysisStatus {
  return value === "analyzing" || value === "failed" ? value : "ready";
}

// --- Backend DTOs (snake_case) -------------------------------------------------

interface ConversationListItemDto {
  id: string;
  hiring_company: string | null;
  role_title: string | null;
  channel: ConversationListItem["channel"];
  direction: ConversationListItem["direction"];
  status: ConversationListItem["status"];
  stage: ConversationListItem["stage"];
  needs_response: boolean;
  updated_at: string;
  /** ADR-006 async-pipeline status. Optional on the wire; defaults to "ready". */
  analysis_status?: string | null;
  /** The latest message's real `sent_at` (event date, FR-09). Optional on the wire. */
  last_message_at?: string | null;
  summary: string | null;
  goal_fit: ConversationListItem["goalFit"];
}

interface PagedConversationsDto {
  items: ConversationListItemDto[];
  total: number;
  page: number;
  page_size: number;
}

interface ConversationDto {
  id: string;
  contact_id: string;
  hiring_company: string | null;
  role_title: string | null;
  channel: Conversation["channel"];
  direction: Conversation["direction"];
  status: Conversation["status"];
  stage: Conversation["stage"];
  outcome: Conversation["outcome"];
  needs_response: boolean;
  /** ADR-006 async-pipeline status. Optional on the wire; defaults to "ready". */
  analysis_status?: string | null;
  next_action: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

interface MessageDto {
  id: string;
  direction: Message["direction"];
  channel: Message["channel"];
  body: string;
  source: Message["source"];
  sent_at: string;
}

interface StageEventDto {
  id: number;
  from_stage: StageEvent["fromStage"];
  to_stage: StageEvent["toStage"];
  at: string | null;
}

interface ConversationDetailDto {
  conversation: ConversationDto;
  messages: MessageDto[];
  stage_events: StageEventDto[];
}

interface ExtractionDto {
  id: string;
  conversation_id: string;
  hiring_company: string | null;
  recruiter_company: string | null;
  is_via_agency: boolean;
  role_title: string | null;
  recruiter_name: string | null;
  seniority: Extraction["seniority"];
  employment_type: Extraction["employmentType"];
  location: string | null;
  remote: Extraction["remote"];
  compensation: string | null;
  tech_stack: string[];
  key_points: string[];
  job_url: string | null;
  summary: string;
  confidence: Record<string, number>;
  edited_by_user: boolean;
}

interface BriefSourceDto {
  title: string;
  url: string;
}

interface BriefDto {
  id: string;
  conversation_id: string;
  researched_company: string;
  company_summary: string | null;
  company_size: string | null;
  news: string[];
  sources: BriefSourceDto[];
  position_source_url: string | null;
  position_requirements: string[];
  position_responsibilities: string[];
  relevance_notes: string | null;
  fit_flags: string[];
  generated_at: string | null;
}

interface FlagDto {
  id: string;
  conversation_id: string;
  type: Flag["type"];
  target: string;
  message: string;
  severity: Flag["severity"];
  verdict: Flag["verdict"];
  user_note: string | null;
  dismissed: boolean;
  created_at: string | null;
}

// --- Mappers -------------------------------------------------------------------

function mapListItem(dto: ConversationListItemDto): ConversationListItem {
  return {
    id: dto.id,
    hiringCompany: dto.hiring_company,
    roleTitle: dto.role_title,
    channel: dto.channel,
    direction: dto.direction,
    status: dto.status,
    stage: dto.stage,
    needsResponse: dto.needs_response,
    updatedAt: dto.updated_at,
    lastMessageAt: dto.last_message_at ?? null,
    analysisStatus: toAnalysisStatus(dto.analysis_status),
    summary: dto.summary,
    goalFit: dto.goal_fit,
  };
}

function mapConversation(dto: ConversationDto): Conversation {
  return {
    id: dto.id,
    contactId: dto.contact_id,
    hiringCompany: dto.hiring_company,
    roleTitle: dto.role_title,
    channel: dto.channel,
    direction: dto.direction,
    status: dto.status,
    stage: dto.stage,
    outcome: dto.outcome,
    needsResponse: dto.needs_response,
    analysisStatus: toAnalysisStatus(dto.analysis_status),
    nextAction: dto.next_action,
    notes: dto.notes,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

function mapMessage(dto: MessageDto): Message {
  return {
    id: dto.id,
    direction: dto.direction,
    channel: dto.channel,
    body: dto.body,
    source: dto.source,
    sentAt: dto.sent_at,
  };
}

function mapStageEvent(dto: StageEventDto): StageEvent {
  return {
    id: dto.id,
    fromStage: dto.from_stage,
    toStage: dto.to_stage,
    at: dto.at,
  };
}

// --- Querystring ---------------------------------------------------------------

/** Map camelCase filters to the backend's snake_case query params, dropping blanks. */
function toQueryString(filters: ConversationFilters): string {
  const params = new URLSearchParams();
  if (filters.stage) params.set("stage", filters.stage);
  if (filters.company && filters.company.trim().length > 0) {
    params.set("company", filters.company.trim());
  }
  if (filters.channel) params.set("channel", filters.channel);
  if (filters.status) params.set("status", filters.status);
  if (filters.direction) params.set("direction", filters.direction);
  if (filters.goalFit) params.set("goal_fit", filters.goalFit);
  if (filters.needsResponse) params.set("needs_response", "true");
  if (filters.page && filters.page > 1) params.set("page", String(filters.page));
  if (filters.pageSize) params.set("page_size", String(filters.pageSize));
  const qs = params.toString();
  return qs.length > 0 ? `?${qs}` : "";
}

// --- Public fetchers -----------------------------------------------------------

/** Server-side read of the FR-12 pipeline list (sorted needs-response-first). */
export async function listConversations(
  filters: ConversationFilters = {},
): Promise<PagedConversations> {
  const res = await fetch(apiUrl(`/conversations${toQueryString(filters)}`), {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to load conversations (${res.status})`);
  }
  const dto = (await res.json()) as PagedConversationsDto;
  return {
    items: dto.items.map(mapListItem),
    total: dto.total,
    page: dto.page,
    pageSize: dto.page_size,
  };
}

/** Server-side read of one conversation with its thread + stage history. */
export async function getConversationDetail(
  id: string,
): Promise<ConversationDetail | null> {
  const res = await fetch(apiUrl(`/conversations/${id}`), { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Failed to load conversation ${id} (${res.status})`);
  }
  const dto = (await res.json()) as ConversationDetailDto;
  return {
    conversation: mapConversation(dto.conversation),
    messages: dto.messages.map(mapMessage),
    stageEvents: dto.stage_events.map(mapStageEvent),
  };
}

/** Server-side read of the structured extraction. Returns null when none exists (404). */
export async function getExtraction(id: string): Promise<Extraction | null> {
  const res = await fetch(apiUrl(`/conversations/${id}/extraction`), {
    cache: "no-store",
  });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Failed to load extraction for ${id} (${res.status})`);
  }
  const dto = (await res.json()) as ExtractionDto;
  return {
    id: dto.id,
    conversationId: dto.conversation_id,
    hiringCompany: dto.hiring_company,
    recruiterCompany: dto.recruiter_company,
    isViaAgency: dto.is_via_agency,
    roleTitle: dto.role_title,
    recruiterName: dto.recruiter_name,
    seniority: dto.seniority,
    employmentType: dto.employment_type,
    location: dto.location,
    remote: dto.remote,
    compensation: dto.compensation,
    techStack: dto.tech_stack,
    keyPoints: dto.key_points,
    jobUrl: dto.job_url,
    summary: dto.summary,
    confidence: dto.confidence,
    editedByUser: dto.edited_by_user,
  };
}

/** Server-side read of the research brief. Returns null when none exists (404). */
export async function getBrief(id: string): Promise<Brief | null> {
  const res = await fetch(apiUrl(`/conversations/${id}/brief`), { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) {
    throw new Error(`Failed to load brief for ${id} (${res.status})`);
  }
  const dto = (await res.json()) as BriefDto;
  return {
    id: dto.id,
    conversationId: dto.conversation_id,
    researchedCompany: dto.researched_company,
    companySummary: dto.company_summary,
    companySize: dto.company_size,
    news: dto.news,
    sources: dto.sources.map((s) => ({ title: s.title, url: s.url })),
    positionSourceUrl: dto.position_source_url,
    positionRequirements: dto.position_requirements,
    positionResponsibilities: dto.position_responsibilities,
    relevanceNotes: dto.relevance_notes,
    fitFlags: dto.fit_flags,
    generatedAt: dto.generated_at,
  };
}

/** Server-side read of the conversation's advisory flags (empty list when none). */
export async function getFlags(id: string): Promise<Flag[]> {
  const res = await fetch(apiUrl(`/conversations/${id}/flags`), { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load flags for ${id} (${res.status})`);
  }
  const dtos = (await res.json()) as FlagDto[];
  return dtos.map((dto) => ({
    id: dto.id,
    conversationId: dto.conversation_id,
    type: dto.type,
    target: dto.target,
    message: dto.message,
    severity: dto.severity,
    verdict: dto.verdict,
    userNote: dto.user_note,
    dismissed: dto.dismissed,
    createdAt: dto.created_at,
  }));
}

interface NoteDto {
  id: string;
  conversation_id: string;
  body: string;
  tags: string[];
  created_at: string | null;
}

/**
 * Server-side read of a conversation's notes (newest-first). Returns an empty
 * array on any error so the page renders even when the endpoint is unavailable.
 */
export async function getNotes(id: string): Promise<Note[]> {
  try {
    const res = await fetch(apiUrl(`/conversations/${id}/notes`), { cache: "no-store" });
    if (!res.ok) return [];
    const dtos = (await res.json()) as NoteDto[];
    return dtos.map((dto) => ({
      id: dto.id,
      conversationId: dto.conversation_id,
      body: dto.body,
      tags: dto.tags,
      createdAt: dto.created_at,
    }));
  } catch {
    return [];
  }
}
