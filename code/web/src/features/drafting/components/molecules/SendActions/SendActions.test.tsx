import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SendActions } from "./SendActions";

const writeText = vi.fn<(text: string) => Promise<void>>();

// `userEvent.setup()` installs its own clipboard stub, so the clipboard tests use
// `fireEvent` (which leaves `navigator.clipboard` untouched) and assert directly
// against our spy. Interaction-only tests still use `userEvent`.
beforeEach(() => {
  writeText.mockReset();
  writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
    writable: true,
  });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SendActions", () => {
  it("copies the current text to the clipboard and confirms", async () => {
    render(
      <SendActions
        text="Hello recruiter"
        onMarkSent={vi.fn()}
        sending={false}
        sent={false}
        error={null}
      />,
    );

    fireEvent.click(screen.getByTestId("draft-copy"));

    await waitFor(() => expect(writeText).toHaveBeenCalledWith("Hello recruiter"));
    expect(await screen.findByTestId("draft-copy-confirm")).toHaveTextContent(/copied/i);
  });

  it("falls back to a selectable copy of the text when clipboard write fails", async () => {
    writeText.mockRejectedValue(new Error("denied"));
    render(
      <SendActions
        text="Hello recruiter"
        onMarkSent={vi.fn()}
        sending={false}
        sent={false}
        error={null}
      />,
    );

    fireEvent.click(screen.getByTestId("draft-copy"));

    expect(await screen.findByTestId("draft-copy-fallback")).toHaveTextContent(
      "Hello recruiter",
    );
  });

  it("renders an Open email mailto link with the URL-encoded body", () => {
    render(
      <SendActions
        text="Hi there & welcome"
        onMarkSent={vi.fn()}
        sending={false}
        sent={false}
        error={null}
      />,
    );
    const link = screen.getByTestId("draft-open-email") as HTMLAnchorElement;
    expect(link.getAttribute("href")).toBe(
      `mailto:?body=${encodeURIComponent("Hi there & welcome")}`,
    );
  });

  it("calls onMarkSent with the current text", async () => {
    const onMarkSent = vi.fn();
    const user = userEvent.setup();
    render(
      <SendActions
        text="Final reply"
        onMarkSent={onMarkSent}
        sending={false}
        sent={false}
        error={null}
      />,
    );

    await user.click(screen.getByTestId("draft-mark-sent"));

    await waitFor(() => expect(onMarkSent).toHaveBeenCalledTimes(1));
  });

  it("shows the sent state once marked sent", () => {
    render(
      <SendActions
        text="Final reply"
        onMarkSent={vi.fn()}
        sending={false}
        sent={true}
        error={null}
      />,
    );
    expect(screen.getByTestId("draft-sent-state")).toHaveTextContent(/reply logged/i);
  });

  it("surfaces a send error inline", () => {
    render(
      <SendActions
        text="Final reply"
        onMarkSent={vi.fn()}
        sending={false}
        sent={false}
        error="Could not reach the backend."
      />,
    );
    expect(screen.getByTestId("draft-send-error")).toHaveTextContent("Could not reach");
  });
});
