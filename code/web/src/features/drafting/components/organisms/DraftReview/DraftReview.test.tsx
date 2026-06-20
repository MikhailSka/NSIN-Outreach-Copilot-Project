import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { editDraft, markSent, regenerateDraft } from "../../../api/drafting.actions";
import type { Draft } from "../../../types/drafting.types";

import { DraftReview } from "./DraftReview";

vi.mock("../../../api/drafting.actions", () => ({
  editDraft: vi.fn(),
  regenerateDraft: vi.fn(),
  markSent: vi.fn(),
}));

const { refreshSpy } = vi.hoisted(() => ({ refreshSpy: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshSpy, push: vi.fn() }),
}));

const mockedEdit = vi.mocked(editDraft);
const mockedRegenerate = vi.mocked(regenerateDraft);
const mockedMarkSent = vi.mocked(markSent);

const writeText = vi.fn<(text: string) => Promise<void>>();

/** (Re)install the clipboard spy — `userEvent.setup()` replaces it, so tests that
 * type first must re-apply this before exercising Copy. */
function installClipboard() {
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
    writable: true,
  });
}

const baseDraft: Draft = {
  id: "draft-1",
  conversationId: "conv-1",
  body: "Thanks for reaching out about the Solution Architect role.",
  tone: "warm_professional",
  lengthTarget: 150,
  includedPoints: ["Mentions the role", "References the tech stack"],
  editedBody: null,
  editedByUser: false,
  isCurrent: true,
  generatedAt: "2026-05-31T00:00:00Z",
};

beforeEach(() => {
  refreshSpy.mockReset();
  mockedEdit.mockReset();
  mockedEdit.mockResolvedValue({ ok: true });
  mockedRegenerate.mockReset();
  mockedRegenerate.mockResolvedValue({ ok: true });
  mockedMarkSent.mockReset();
  mockedMarkSent.mockResolvedValue({ ok: true });

  writeText.mockReset();
  writeText.mockResolvedValue(undefined);
  installClipboard();
});

describe("DraftReview", () => {
  it("shows an empty state when there is no draft", () => {
    render(<DraftReview conversationId="conv-1" draft={null} />);
    expect(screen.getByTestId("draft-empty")).toBeInTheDocument();
    expect(screen.queryByTestId("draft-editor")).not.toBeInTheDocument();
  });

  it("renders the generated body in the editable textarea", () => {
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);
    const editor = screen.getByTestId("draft-editor") as HTMLTextAreaElement;
    expect(editor.value).toBe(baseDraft.body);
  });

  it("prefers the edited body over the generated body and shows the edited badge", () => {
    render(
      <DraftReview
        conversationId="conv-1"
        draft={{ ...baseDraft, editedBody: "My own revision.", editedByUser: true }}
      />,
    );
    expect((screen.getByTestId("draft-editor") as HTMLTextAreaElement).value).toBe(
      "My own revision.",
    );
    expect(screen.getByTestId("draft-edited-badge")).toBeInTheDocument();
  });

  it("does not show the edited badge for an unedited draft", () => {
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);
    expect(screen.queryByTestId("draft-edited-badge")).not.toBeInTheDocument();
  });

  it("lists the points the draft weaves in", () => {
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);
    const points = screen.getByTestId("draft-included-points");
    expect(points).toHaveTextContent("Mentions the role");
    expect(points).toHaveTextContent("References the tech stack");
  });

  it("calls editDraft with the textarea content when Save edit is clicked", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    const editor = screen.getByTestId("draft-editor");
    await user.clear(editor);
    await user.type(editor, "A tightened reply.");
    await user.click(screen.getByTestId("draft-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit).toHaveBeenCalledWith("conv-1", "A tightened reply.");
  });

  it("shows a confirmation after a successful save", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    await user.click(screen.getByTestId("draft-save"));

    expect(await screen.findByTestId("draft-save-confirm")).toBeInTheDocument();
  });

  it("calls regenerateDraft with the selected tone", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    fireEvent.click(screen.getByTestId("draft-tone"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Formal" }));
    await user.click(screen.getByTestId("draft-regenerate-menu-run"));

    await waitFor(() => expect(mockedRegenerate).toHaveBeenCalledTimes(1));
    expect(mockedRegenerate).toHaveBeenCalledWith("conv-1", "formal", null);
  });

  it("refreshes the route after a successful regenerate so the new draft shows", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    await user.click(screen.getByTestId("draft-regenerate-menu-run"));

    await waitFor(() => expect(refreshSpy).toHaveBeenCalled());
  });

  it("surfaces the no-profile error when regenerate fails", async () => {
    mockedRegenerate.mockResolvedValue({
      ok: false,
      error: "No active profile to ground the draft.",
    });
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    await user.click(screen.getByTestId("draft-regenerate-menu-run"));

    expect(await screen.findByTestId("draft-regenerate-error")).toHaveTextContent(
      "No active profile",
    );
  });

  it("copies the current text via navigator.clipboard and confirms", async () => {
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    // `fireEvent` leaves our clipboard spy in place (userEvent would replace it).
    fireEvent.click(screen.getByTestId("draft-copy"));

    await waitFor(() => expect(writeText).toHaveBeenCalledWith(baseDraft.body));
    expect(await screen.findByTestId("draft-copy-confirm")).toHaveTextContent(/copied/i);
  });

  it("copies the live textarea value, not the original draft", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    const editor = screen.getByTestId("draft-editor");
    await user.clear(editor);
    await user.type(editor, "Edited before copy.");

    // userEvent.setup() swapped in its own clipboard — restore our spy, then click
    // via fireEvent so the component calls navigator.clipboard.writeText directly.
    installClipboard();
    fireEvent.click(screen.getByTestId("draft-copy"));

    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Edited before copy."));
  });

  it("calls markSent with the current text and shows the sent state", async () => {
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    await user.click(screen.getByTestId("draft-mark-sent"));

    await waitFor(() => expect(mockedMarkSent).toHaveBeenCalledTimes(1));
    expect(mockedMarkSent).toHaveBeenCalledWith("conv-1", baseDraft.body);
    expect(await screen.findByTestId("draft-sent-state")).toHaveTextContent(/reply logged/i);
  });

  it("surfaces a send error inline when markSent fails", async () => {
    mockedMarkSent.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<DraftReview conversationId="conv-1" draft={baseDraft} />);

    await user.click(screen.getByTestId("draft-mark-sent"));

    expect(await screen.findByTestId("draft-send-error")).toHaveTextContent(
      "Could not reach",
    );
  });

  it("re-seeds the editor when a new draft replaces the current one (key remount)", () => {
    // Regenerate / Re-analyze mint a NEW draft id; the call site keys DraftReview on
    // draft.id, so React remounts it and the editor must show the fresh body. This
    // is the exact behaviour that was broken: the editor stayed on the stale text.
    const { rerender } = render(
      <DraftReview key={baseDraft.id} conversationId="conv-1" draft={baseDraft} />,
    );
    expect((screen.getByTestId("draft-editor") as HTMLTextAreaElement).value).toBe(
      baseDraft.body,
    );

    const regenerated: Draft = {
      ...baseDraft,
      id: "draft-2",
      body: "A freshly generated casual reply.",
    };
    rerender(
      <DraftReview key={regenerated.id} conversationId="conv-1" draft={regenerated} />,
    );

    expect((screen.getByTestId("draft-editor") as HTMLTextAreaElement).value).toBe(
      "A freshly generated casual reply.",
    );
  });

  it("keeps an in-progress edit when the same draft updates in place (same id)", async () => {
    // An inline edit (editDraft) keeps the SAME draft id — no remount — so the
    // user's unsaved text must survive the subsequent route refresh.
    const user = userEvent.setup();
    const { rerender } = render(
      <DraftReview key={baseDraft.id} conversationId="conv-1" draft={baseDraft} />,
    );
    const editor = screen.getByTestId("draft-editor");
    await user.clear(editor);
    await user.type(editor, "My in-progress edit.");

    rerender(
      <DraftReview
        key={baseDraft.id}
        conversationId="conv-1"
        draft={{ ...baseDraft, editedByUser: true }}
      />,
    );

    expect((editor as HTMLTextAreaElement).value).toBe("My in-progress edit.");
  });
});
