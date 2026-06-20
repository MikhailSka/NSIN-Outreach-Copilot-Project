import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { pasteMessage } from "../../../api/intake.actions";

import { PasteForm } from "./PasteForm";

vi.mock("../../../api/intake.actions", () => ({
  pasteMessage: vi.fn(),
}));

const mockedPasteMessage = vi.mocked(pasteMessage);

describe("PasteForm", () => {
  beforeEach(() => {
    mockedPasteMessage.mockReset();
    mockedPasteMessage.mockResolvedValue({ ok: true, conversationId: "conv-123" });
  });

  it("renders the body textarea, source select, date picker and submit button", () => {
    render(<PasteForm />);
    expect(screen.getByTestId("paste-body")).toBeInTheDocument();
    expect(screen.getByTestId("paste-source")).toBeInTheDocument();
    expect(screen.getByTestId("paste-date")).toBeInTheDocument();
    expect(screen.getByTestId("paste-submit")).toBeInTheDocument();
  });

  it("defaults the date picker to today", () => {
    render(<PasteForm />);
    const today = new Date();
    const expected = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    expect(screen.getByTestId("paste-date")).toHaveValue(expected);
  });

  it("sends today's date as messageDate by default", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "A pasted message");
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(mockedPasteMessage).toHaveBeenCalledTimes(1));
    const today = new Date();
    const expected = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    expect(mockedPasteMessage.mock.calls[0][0].messageDate).toBe(expected);
  });

  it("sends a chosen past date as messageDate", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "An older message");
    // Override the default with a back-dated value.
    await user.clear(screen.getByTestId("paste-date"));
    await user.type(screen.getByTestId("paste-date"), "2026-01-15");
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(mockedPasteMessage).toHaveBeenCalledTimes(1));
    expect(mockedPasteMessage.mock.calls[0][0].messageDate).toBe("2026-01-15");
  });

  it("blocks submission while the body is empty", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    expect(screen.getByTestId("paste-submit")).toBeDisabled();

    // whitespace-only body keeps it disabled
    await user.type(screen.getByTestId("paste-body"), "   ");
    expect(screen.getByTestId("paste-submit")).toBeDisabled();
    expect(mockedPasteMessage).not.toHaveBeenCalled();
  });

  it("calls pasteMessage with the entered body and selected source", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "Hi, we have a role for you");
    fireEvent.click(screen.getByTestId("paste-source"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Email" }));
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(mockedPasteMessage).toHaveBeenCalledTimes(1));
    const arg = mockedPasteMessage.mock.calls[0][0];
    expect(arg.body).toBe("Hi, we have a role for you");
    expect(arg.source).toBe("email");
  });

  it("includes optional sender fields when provided", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "Hello there");
    await user.type(screen.getByTestId("paste-sender-name"), "Jane Recruiter");
    await user.type(screen.getByTestId("paste-sender-email"), "jane@acme.com");
    await user.type(screen.getByTestId("paste-job-url"), "https://acme.com/jobs/1");
    await user.click(screen.getByTestId("paste-submit"));

    await waitFor(() => expect(mockedPasteMessage).toHaveBeenCalledTimes(1));
    const arg = mockedPasteMessage.mock.calls[0][0];
    expect(arg.senderName).toBe("Jane Recruiter");
    expect(arg.senderEmail).toBe("jane@acme.com");
    expect(arg.jobUrl).toBe("https://acme.com/jobs/1");
  });

  it("shows the created conversation id on success", async () => {
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "A pasted message");
    await user.click(screen.getByTestId("paste-submit"));

    const success = await screen.findByTestId("paste-success");
    expect(success).toHaveTextContent("conv-123");
  });

  it("shows an error message when the action fails", async () => {
    mockedPasteMessage.mockResolvedValue({ ok: false, error: "Could not save the message (500)." });
    const user = userEvent.setup();
    render(<PasteForm />);

    await user.type(screen.getByTestId("paste-body"), "A pasted message");
    await user.click(screen.getByTestId("paste-submit"));

    expect(await screen.findByTestId("paste-error")).toHaveTextContent("Could not save");
  });
});
