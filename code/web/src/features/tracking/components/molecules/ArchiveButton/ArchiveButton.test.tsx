import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { archiveConversation } from "../../../api/tracking.actions";

import { ArchiveButton } from "./ArchiveButton";

vi.mock("../../../api/tracking.actions", () => ({
  archiveConversation: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedArchive = vi.mocked(archiveConversation);

describe("ArchiveButton", () => {
  beforeEach(() => {
    mockedArchive.mockReset();
    mockedArchive.mockResolvedValue({ ok: true });
  });

  it("renders an archive button", () => {
    render(<ArchiveButton conversationId="conv-1" />);
    expect(screen.getByTestId("archive-button")).toHaveTextContent(/archive/i);
  });

  it("calls archiveConversation with the id when clicked", async () => {
    const user = userEvent.setup();
    render(<ArchiveButton conversationId="conv-1" />);

    await user.click(screen.getByTestId("archive-button"));

    await waitFor(() => expect(mockedArchive).toHaveBeenCalledTimes(1));
    expect(mockedArchive.mock.calls[0][0]).toBe("conv-1");
  });

  it("shows a confirmation after archiving", async () => {
    const user = userEvent.setup();
    render(<ArchiveButton conversationId="conv-1" />);

    await user.click(screen.getByTestId("archive-button"));

    expect(await screen.findByTestId("archive-confirm")).toBeInTheDocument();
  });

  it("surfaces an error when archiving fails", async () => {
    mockedArchive.mockResolvedValue({
      ok: false,
      error: "Closing a conversation requires an outcome.",
    });
    const user = userEvent.setup();
    render(<ArchiveButton conversationId="conv-1" />);

    await user.click(screen.getByTestId("archive-button"));

    expect(await screen.findByTestId("archive-error")).toHaveTextContent("requires an outcome");
  });
});
