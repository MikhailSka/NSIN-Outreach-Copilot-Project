import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type {
  Brief,
  ConversationDetail,
  Extraction,
  Flag,
  Note,
} from "../../../types/tracking.types";

import { ConversationWorkspace } from "./ConversationWorkspace";

// The composed client molecules call Server Actions; stub them so the organism
// renders in jsdom without hitting the network.
vi.mock("../../../api/tracking.actions", () => ({
  analyzeConversation: vi.fn(),
  getAnalysisStatus: vi.fn(),
  addNote: vi.fn(),
  deleteNote: vi.fn(),
  addMessage: vi.fn(),
  editExtraction: vi.fn(),
  archiveConversation: vi.fn(),
  deleteConversation: vi.fn(),
  proposeAiEdit: vi.fn(),
  applyAiEdit: vi.fn(),
  updateConversation: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const detail: ConversationDetail = {
  conversation: {
    id: "conv-1",
    contactId: "contact-1",
    hiringCompany: null,
    roleTitle: "Solutions Architect",
    channel: "linkedin",
    direction: "inbound",
    status: "open",
    stage: "new",
    outcome: null,
    needsResponse: true,
    analysisStatus: "ready",
    nextAction: null,
    notes: null,
    createdAt: "2026-05-31T00:00:00Z",
    updatedAt: "2026-05-31T00:00:00Z",
  },
  messages: [
    {
      id: "msg-1",
      direction: "inbound",
      channel: "linkedin",
      body: "Hi, we have a role for you",
      source: "paste",
      sentAt: "2026-05-31T00:00:00Z",
    },
  ],
  stageEvents: [],
};

const flags: Flag[] = [
  {
    id: "flag-1",
    conversationId: "conv-1",
    type: "ambiguous",
    target: "duplicate",
    message: "Possible duplicate.",
    severity: "warn",
    verdict: null,
    userNote: null,
    dismissed: false,
    createdAt: "2026-05-31T00:00:00Z",
  },
];

const notes: Note[] = [];

describe("ConversationWorkspace", () => {
  it("renders an Unknown company header when none is set", () => {
    render(
      <ConversationWorkspace
        detail={detail}
        extraction={null}
        brief={null}
        draftSlot={<div data-testid="draft-review" />}
        flags={flags}
        notes={notes}
      />,
    );
    expect(screen.getByTestId("workspace-company")).toHaveTextContent("Unknown company");
  });

  it("renders the analysis control, draft slot, notes panel, thread and manage sections", () => {
    render(
      <ConversationWorkspace
        detail={detail}
        extraction={null}
        brief={null}
        draftSlot={<div data-testid="draft-review" />}
        flags={flags}
        notes={notes}
      />,
    );
    expect(screen.getByTestId("analyze-menu-run")).toBeInTheDocument();
    expect(screen.getByTestId("analysis-status")).toHaveTextContent("Not analyzed");
    expect(screen.getByTestId("draft-review")).toBeInTheDocument();
    expect(screen.getByTestId("notes-panel")).toBeInTheDocument();
    expect(screen.getByTestId("add-message-button")).toBeInTheDocument();
    expect(screen.getByTestId("conversation-controls")).toBeInTheDocument();
    expect(screen.getByTestId("archive-button")).toBeInTheDocument();
    // FR-18 delete control and FR-19 AI-edit panel are part of the workspace.
    expect(screen.getByTestId("delete-conversation-button")).toBeInTheDocument();
    expect(screen.getByTestId("ai-edit-panel")).toBeInTheDocument();
  });

  it("shows the conversation event date (the latest message's sent_at)", () => {
    render(
      <ConversationWorkspace
        detail={detail}
        extraction={null}
        brief={null}
        draftSlot={<div data-testid="draft-review" />}
        flags={flags}
        notes={notes}
      />,
    );
    // The fixture's only message is sent_at 2026-05-31 → the header shows that date,
    // not the ingest/insert time.
    expect(screen.getByTestId("conversation-event-date")).toHaveTextContent("2026");
  });

  it("links back to the conversations list", () => {
    render(
      <ConversationWorkspace
        detail={detail}
        extraction={null}
        brief={null}
        draftSlot={<div data-testid="draft-review" />}
        flags={flags}
        notes={notes}
      />,
    );
    expect(screen.getByTestId("conversation-back")).toHaveAttribute("href", "/conversations");
  });

  it("reads 'Analyzed' once an extraction exists", () => {
    const extraction: Extraction = {
      id: "ext-1",
      conversationId: "conv-1",
      hiringCompany: "Acme Corp",
      recruiterCompany: null,
      isViaAgency: false,
      roleTitle: "Solutions Architect",
      recruiterName: "Jane",
      seniority: "senior",
      employmentType: "perm",
      location: "Warsaw",
      remote: "hybrid",
      compensation: null,
      techStack: [],
      keyPoints: [],
      jobUrl: null,
      summary: "A role.",
      confidence: {},
      editedByUser: false,
    };
    const brief: Brief | null = null;
    render(
      <ConversationWorkspace
        detail={{
          ...detail,
          conversation: { ...detail.conversation, hiringCompany: "Acme Corp" },
        }}
        extraction={extraction}
        brief={brief}
        draftSlot={<div data-testid="draft-review" />}
        flags={[]}
        notes={notes}
      />,
    );
    expect(screen.getByTestId("workspace-company")).toHaveTextContent("Acme Corp");
    expect(screen.getByTestId("analysis-status")).toHaveTextContent("Analyzed");
  });
});
