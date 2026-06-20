// Domain view-models for the tracking feature (FR-08/09/10/12).
// Mirror the backend tracking / fit / extraction / research / drafting contracts.
// Field names are camelCase; enum unions match the backend StrEnum values verbatim.

export type Channel = "email" | "linkedin" | "other";
export type Direction = "inbound" | "outbound";
export type ConversationStatus = "open" | "snoozed" | "closed";
export type ConversationStage =
  | "new"
  | "researching"
  | "replied"
  | "in_conversation"
  | "interview"
  | "offer"
  | "closed";
export type ConversationOutcome = "won" | "lost";
export type GoalFit = "on_target" | "below_target" | "off_target";
export type MessageSource = "email" | "paste" | "import" | "manual";
/** ADR-006 async-pipeline status: a background pass is running / done / crashed. */
export type AnalysisStatus = "analyzing" | "ready" | "failed";
export type FlagType = "goal_fit" | "profile_gap" | "low_confidence" | "ambiguous";
export type FlagSeverity = "info" | "warn";
export type Seniority = "junior" | "mid" | "senior" | "lead" | "exec";
export type EmploymentType = "perm" | "contract" | "b2b" | "other";
export type RemoteMode = "onsite" | "hybrid" | "remote";

/** One row of the FR-12 pipeline list (`GET /conversations`). */
export interface ConversationListItem {
  id: string;
  hiringCompany: string | null;
  roleTitle: string | null;
  channel: Channel;
  direction: Direction;
  status: ConversationStatus;
  stage: ConversationStage;
  needsResponse: boolean;
  /** Conversation row update time (audit). NOT the event date — see `lastMessageAt`. */
  updatedAt: string;
  /**
   * The conversation's **event date** (FR-09): the latest message's real `sent_at`,
   * the same value the backend list orders by. Optional because the list DTO only
   * exposes it when present; the row falls back to `updatedAt` when it is null.
   */
  lastMessageAt: string | null;
  /** ADR-006 async-pipeline status; drives the per-row "Analyzing…" badge. Defaults to "ready". */
  analysisStatus: AnalysisStatus;
  summary: string | null;
  goalFit: GoalFit | null;
}

/** A page of FR-12 list rows plus the total count for the same filters. */
export interface PagedConversations {
  items: ConversationListItem[];
  total: number;
  page: number;
  pageSize: number;
}

/** The filter set the FR-12 list accepts; all combine with AND. */
export interface ConversationFilters {
  stage?: ConversationStage;
  company?: string;
  channel?: Channel;
  status?: ConversationStatus;
  needsResponse?: boolean;
  direction?: Direction;
  goalFit?: GoalFit;
  page?: number;
  pageSize?: number;
}

/** A curated pipeline record (FR-09/FR-10). */
export interface Conversation {
  id: string;
  contactId: string;
  hiringCompany: string | null;
  roleTitle: string | null;
  channel: Channel;
  direction: Direction;
  status: ConversationStatus;
  stage: ConversationStage;
  outcome: ConversationOutcome | null;
  needsResponse: boolean;
  /** ADR-006 async-pipeline status; drives the "Analyzing…" badge on the detail header. */
  analysisStatus: AnalysisStatus;
  nextAction: string | null;
  notes: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

/** A single verbatim thread message (FR-09). */
export interface Message {
  id: string;
  direction: Direction;
  channel: Channel;
  body: string;
  source: MessageSource;
  sentAt: string;
}

/** An append-only stage transition (FR-10). */
export interface StageEvent {
  id: number;
  fromStage: ConversationStage | null;
  toStage: ConversationStage;
  at: string | null;
}

/** The full conversation read-model for `GET /conversations/{id}`. */
export interface ConversationDetail {
  conversation: Conversation;
  messages: Message[];
  stageEvents: StageEvent[];
}

/** A cited reference for a brief claim (FR-06). */
export interface BriefSource {
  title: string;
  url: string;
}

/** The persisted company + position research brief (FR-06). */
export interface Brief {
  id: string;
  conversationId: string;
  researchedCompany: string;
  companySummary: string | null;
  companySize: string | null;
  news: string[];
  sources: BriefSource[];
  positionSourceUrl: string | null;
  positionRequirements: string[];
  positionResponsibilities: string[];
  relevanceNotes: string | null;
  fitFlags: string[];
  generatedAt: string | null;
}

/** The persisted structured extraction for a conversation (FR-05). */
export interface Extraction {
  id: string;
  conversationId: string;
  hiringCompany: string | null;
  recruiterCompany: string | null;
  isViaAgency: boolean;
  roleTitle: string | null;
  recruiterName: string | null;
  seniority: Seniority | null;
  employmentType: EmploymentType | null;
  location: string | null;
  remote: RemoteMode | null;
  compensation: string | null;
  techStack: string[];
  keyPoints: string[];
  jobUrl: string | null;
  summary: string;
  confidence: Record<string, number>;
  /** True once the user has hand-edited the extraction (guards re-extraction). */
  editedByUser: boolean;
}

/**
 * Body for the editExtraction Server Action (camelCase). Every field is optional;
 * only the fields present are PATCHed. List fields are sent as arrays.
 */
export interface ExtractionPatch {
  hiringCompany?: string | null;
  recruiterCompany?: string | null;
  roleTitle?: string | null;
  recruiterName?: string | null;
  seniority?: Seniority | null;
  employmentType?: EmploymentType | null;
  location?: string | null;
  remote?: RemoteMode | null;
  compensation?: string | null;
  techStack?: string[];
  keyPoints?: string[];
  jobUrl?: string | null;
  summary?: string;
}

/**
 * Body for the editBrief Server Action (camelCase). Every field is optional;
 * only the fields present are PATCHed. List fields are sent as arrays.
 */
export interface BriefPatch {
  companySummary?: string;
  companySize?: string;
  news?: string[];
  positionRequirements?: string[];
  positionResponsibilities?: string[];
  relevanceNotes?: string;
}

/** One persisted advisory flag for a conversation (FR-08). */
export interface Flag {
  id: string;
  conversationId: string;
  type: FlagType;
  target: string;
  message: string;
  severity: FlagSeverity;
  verdict: GoalFit | null;
  userNote: string | null;
  dismissed: boolean;
  createdAt: string | null;
}

/** Body for the updateConversation Server Action (camelCase). */
export interface ConversationPatch {
  stage?: ConversationStage;
  outcome?: ConversationOutcome;
  status?: ConversationStatus;
  notes?: string;
  nextAction?: string;
}

/** A user note attached to a conversation (FR-20). */
export interface Note {
  id: string;
  conversationId: string;
  body: string;
  tags: string[];
  createdAt: string | null;
}

/** Body for the addMessage Server Action — append a verbatim thread message (FR-09). */
export interface AddMessageInput {
  direction: Direction;
  body: string;
  /** Optional ISO timestamp; the backend defaults to "now" when omitted. */
  sentAt?: string;
}

/** Typed result returned by tracking Server Actions. */
export type ActionResult =
  | { ok: true }
  | { ok: false; error: string };

// --- FR-18 delete --------------------------------------------------------------

/**
 * Result of the deleteConversation Server Action (FR-18). A success carries
 * nothing (the conversation is gone); the caller navigates back to the list.
 */
export type DeleteResult =
  | { ok: true }
  | { ok: false; error: string };

// --- FR-19 AI-assisted edit ----------------------------------------------------

/** What a single FR-19 patch op acts on — mirrors the backend `EditTarget`. */
export type EditTarget = "brief" | "note" | "message" | "field";

/** The kind of change an op performs — mirrors the backend `EditOp`. */
export type EditOp = "set" | "append";

/**
 * One structured op in a proposed AI-edit patch (FR-19). The wire shape is the
 * SAME field set the propose endpoint returns, so it can be sent straight back to
 * apply unchanged. `before` is the current value (empty for a brand-new message);
 * `after` is the proposed value / message body; `field` names the brief or scalar
 * field (null for a note or message).
 */
export interface PatchOp {
  target: EditTarget;
  op: EditOp;
  after: string;
  field: string | null;
  before: string;
}

/**
 * The outcome of an AI-edit propose run (`POST /conversations/{id}/ai-edit`):
 * a grounded patch the user can preview + confirm, or a refusal (NFR-06).
 * `grounded=true` ⇒ `proposedPatch` holds the ops, `refusalReason` is null.
 * `grounded=false` ⇒ `proposedPatch` is empty and `refusalReason` explains why.
 */
export interface AiEditProposal {
  grounded: boolean;
  refusalReason: string | null;
  proposedPatch: PatchOp[];
}

/** Result of the proposeAiEdit / applyAiEdit Server Actions: a proposal, or a hard error. */
export type AiEditResult =
  | { ok: true; proposal: AiEditProposal }
  | { ok: false; error: string };

/** Input for the proposeAiEdit Server Action — the instruction + optional grounding. */
export interface AiEditInput {
  instruction: string;
  context?: string;
}

/** What `POST /conversations/{id}/analyze` reports back (FR-05/06/07 pipeline). */
export interface AnalyzeOutcome {
  conversationId: string;
  hasExtraction: boolean;
  hasBrief: boolean;
  hasDraft: boolean;
  /** Per-step degradation messages; non-empty means the run partially failed. */
  errors: string[];
}

/** Result of the analyzeConversation Server Action: the outcome, or a hard error. */
export type AnalyzeResult =
  | { ok: true; outcome: AnalyzeOutcome }
  | { ok: false; error: string };

/**
 * Result of the getAnalysisStatus Server Action (ADR-006): the conversation's current
 * async-pipeline status from `GET /conversations/{id}/analysis-status`, or a hard
 * error. The polling watcher reads `status` to decide when to refresh the route.
 */
export type AnalysisStatusResult =
  | { ok: true; status: AnalysisStatus }
  | { ok: false; error: string };
