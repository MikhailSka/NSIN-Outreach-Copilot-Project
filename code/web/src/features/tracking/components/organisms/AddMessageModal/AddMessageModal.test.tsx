import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { addMessage } from "../../../api/tracking.actions";

import { AddMessageModal } from "./AddMessageModal";

vi.mock("../../../api/tracking.actions", () => ({
  addMessage: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedAddMessage = vi.mocked(addMessage);

describe("AddMessageModal", () => {
  beforeEach(() => {
    mockedAddMessage.mockReset();
    mockedAddMessage.mockResolvedValue({ ok: true });
  });

  it("renders nothing when closed", () => {
    render(<AddMessageModal conversationId="conv-1" open={false} onClose={vi.fn()} />);
    expect(screen.queryByTestId("add-message-form")).not.toBeInTheDocument();
  });

  it("renders direction and body inputs when open", () => {
    render(<AddMessageModal conversationId="conv-1" open onClose={vi.fn()} />);
    expect(screen.getByTestId("add-message-form")).toBeInTheDocument();
    expect(screen.getByTestId("add-message-direction")).toBeInTheDocument();
    expect(screen.getByTestId("add-message-body")).toBeInTheDocument();
  });

  it("blocks submission while the body is empty", async () => {
    render(<AddMessageModal conversationId="conv-1" open onClose={vi.fn()} />);
    expect(screen.getByTestId("add-message-submit")).toBeDisabled();
    expect(mockedAddMessage).not.toHaveBeenCalled();
  });

  it("calls addMessage with an inbound message and body", async () => {
    const user = userEvent.setup();
    render(<AddMessageModal conversationId="conv-1" open onClose={vi.fn()} />);

    fireEvent.click(screen.getByTestId("add-message-direction"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Inbound (received)" }));
    await user.type(screen.getByTestId("add-message-body"), "Thanks for the reply!");
    await user.click(screen.getByTestId("add-message-submit"));

    await waitFor(() => expect(mockedAddMessage).toHaveBeenCalledTimes(1));
    expect(mockedAddMessage.mock.calls[0][0]).toBe("conv-1");
    expect(mockedAddMessage.mock.calls[0][1]).toMatchObject({
      direction: "inbound",
      body: "Thanks for the reply!",
    });
  });

  it("calls addMessage with an outbound message when selected", async () => {
    const user = userEvent.setup();
    render(<AddMessageModal conversationId="conv-1" open onClose={vi.fn()} />);

    fireEvent.click(screen.getByTestId("add-message-direction"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Outbound (sent)" }));
    await user.type(screen.getByTestId("add-message-body"), "Here is my reply");
    await user.click(screen.getByTestId("add-message-submit"));

    await waitFor(() => expect(mockedAddMessage).toHaveBeenCalledTimes(1));
    expect(mockedAddMessage.mock.calls[0][1]).toMatchObject({
      direction: "outbound",
      body: "Here is my reply",
    });
  });

  it("passes an optional sent-at date when provided", async () => {
    const user = userEvent.setup();
    render(<AddMessageModal conversationId="conv-1" open onClose={vi.fn()} />);

    await user.type(screen.getByTestId("add-message-body"), "A message");
    fireEvent.change(screen.getByTestId("add-message-sent-at"), {
      target: { value: "2026-05-01" },
    });
    await user.click(screen.getByTestId("add-message-submit"));

    await waitFor(() => expect(mockedAddMessage).toHaveBeenCalledTimes(1));
    expect(mockedAddMessage.mock.calls[0][1].sentAt).toContain("2026-05-01");
  });

  it("closes on success", async () => {
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<AddMessageModal conversationId="conv-1" open onClose={onClose} />);

    await user.type(screen.getByTestId("add-message-body"), "A message");
    await user.click(screen.getByTestId("add-message-submit"));

    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
  });

  it("shows an error and stays open when the action fails", async () => {
    mockedAddMessage.mockResolvedValue({
      ok: false,
      error: "Could not add the message (500).",
    });
    const onClose = vi.fn();
    const user = userEvent.setup();
    render(<AddMessageModal conversationId="conv-1" open onClose={onClose} />);

    await user.type(screen.getByTestId("add-message-body"), "A message");
    await user.click(screen.getByTestId("add-message-submit"));

    expect(await screen.findByTestId("add-message-error")).toHaveTextContent(
      "Could not add",
    );
    expect(onClose).not.toHaveBeenCalled();
  });
});
