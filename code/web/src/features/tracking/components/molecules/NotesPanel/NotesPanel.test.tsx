import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { addNote, deleteNote } from "../../../api/tracking.actions";
import type { Note } from "../../../types/tracking.types";

import { NotesPanel } from "./NotesPanel";

vi.mock("../../../api/tracking.actions", () => ({
  addNote: vi.fn(),
  deleteNote: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedAddNote = vi.mocked(addNote);
const mockedDeleteNote = vi.mocked(deleteNote);

const note1: Note = {
  id: "note-1",
  conversationId: "conv-1",
  body: "This looks like a great fit",
  tags: ["Good fit", "Follow-up"],
  createdAt: "2026-06-01T12:00:00Z",
};

const note2: Note = {
  id: "note-2",
  conversationId: "conv-1",
  body: "Missing kubernetes experience",
  tags: ["Gap"],
  createdAt: "2026-06-02T08:00:00Z",
};

describe("NotesPanel", () => {
  beforeEach(() => {
    mockedAddNote.mockReset();
    mockedAddNote.mockResolvedValue({ ok: true });
    mockedDeleteNote.mockReset();
    mockedDeleteNote.mockResolvedValue({ ok: true });
  });

  it("renders the notes panel root", () => {
    render(<NotesPanel conversationId="conv-1" notes={[]} />);
    expect(screen.getByTestId("notes-panel")).toBeInTheDocument();
  });

  it("shows the empty state when there are no notes", () => {
    render(<NotesPanel conversationId="conv-1" notes={[]} />);
    expect(screen.getByTestId("notes-empty")).toBeInTheDocument();
  });

  it("renders one note-row per note with body and tags", () => {
    render(<NotesPanel conversationId="conv-1" notes={[note1, note2]} />);
    const rows = screen.getAllByTestId("note-row");
    expect(rows).toHaveLength(2);

    expect(rows[0]).toHaveTextContent("This looks like a great fit");
    expect(rows[0]).toHaveTextContent("Good fit");
    expect(rows[0]).toHaveTextContent("Follow-up");

    expect(rows[1]).toHaveTextContent("Missing kubernetes experience");
    expect(rows[1]).toHaveTextContent("Gap");
  });

  it("shows the goal-fit chip when goalFit is set", () => {
    render(
      <NotesPanel conversationId="conv-1" notes={[]} goalFit="on_target" />,
    );
    expect(screen.getByTestId("notes-goal-fit-badge")).toBeInTheDocument();
    expect(screen.getByTestId("notes-goal-fit-badge")).toHaveTextContent("on target");
  });

  it("does not render the goal-fit chip when goalFit is absent", () => {
    render(<NotesPanel conversationId="conv-1" notes={[]} />);
    expect(screen.queryByTestId("notes-goal-fit-badge")).not.toBeInTheDocument();
  });

  it("disables the Add note button when the body is empty", () => {
    render(<NotesPanel conversationId="conv-1" notes={[]} />);
    expect(screen.getByTestId("add-note")).toBeDisabled();
  });

  it("enables the Add note button once body is non-empty", async () => {
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[]} />);
    await user.type(screen.getByTestId("note-body"), "Hello");
    expect(screen.getByTestId("add-note")).not.toBeDisabled();
  });

  it("calls addNote with the body and selected preset tags", async () => {
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[]} />);

    await user.type(screen.getByTestId("note-body"), "Good opportunity");
    // Toggle two preset chips
    await user.click(screen.getByRole("button", { name: "Good fit" }));
    await user.click(screen.getByRole("button", { name: "Follow-up" }));
    await user.click(screen.getByTestId("add-note"));

    await waitFor(() => expect(mockedAddNote).toHaveBeenCalledTimes(1));
    const [cid, body, tags] = mockedAddNote.mock.calls[0];
    expect(cid).toBe("conv-1");
    expect(body).toBe("Good opportunity");
    expect(tags).toContain("Good fit");
    expect(tags).toContain("Follow-up");
  });

  it("calls addNote with a custom tag added via Enter", async () => {
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[]} />);

    await user.type(screen.getByTestId("note-body"), "Custom note");
    await user.type(screen.getByTestId("custom-tag-input"), "MyTag{Enter}");
    await user.click(screen.getByTestId("add-note"));

    await waitFor(() => expect(mockedAddNote).toHaveBeenCalledTimes(1));
    const [, , tags] = mockedAddNote.mock.calls[0];
    expect(tags).toContain("MyTag");
  });

  it("clears the form after a successful add", async () => {
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[]} />);

    await user.type(screen.getByTestId("note-body"), "Some note");
    await user.click(screen.getByTestId("add-note"));

    await waitFor(() => mockedAddNote.mock.calls.length > 0);
    expect((screen.getByTestId("note-body") as HTMLTextAreaElement).value).toBe("");
  });

  it("surfaces an error inline when addNote fails", async () => {
    mockedAddNote.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[]} />);

    await user.type(screen.getByTestId("note-body"), "Failing note");
    await user.click(screen.getByTestId("add-note"));

    expect(await screen.findByTestId("add-note-error")).toHaveTextContent(
      "Could not reach",
    );
  });

  it("calls deleteNote with the note and conversation ids when × is clicked", async () => {
    const user = userEvent.setup();
    render(<NotesPanel conversationId="conv-1" notes={[note1]} />);

    const row = screen.getByTestId("note-row");
    await user.click(within(row).getByTestId("note-delete"));

    await waitFor(() => expect(mockedDeleteNote).toHaveBeenCalledTimes(1));
    expect(mockedDeleteNote.mock.calls[0][0]).toBe("note-1");
    expect(mockedDeleteNote.mock.calls[0][1]).toBe("conv-1");
  });
});
