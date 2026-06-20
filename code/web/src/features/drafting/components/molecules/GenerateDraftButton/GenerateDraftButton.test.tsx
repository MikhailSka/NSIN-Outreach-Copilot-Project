import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

vi.mock("../../../api/drafting.actions", () => ({ regenerateDraft: vi.fn() }));

import { removeTask } from "@/shared/lib/task-store";

import { regenerateDraft } from "../../../api/drafting.actions";

import { GenerateDraftButton } from "./GenerateDraftButton";

const mockedRegenerate = vi.mocked(regenerateDraft);

describe("GenerateDraftButton", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedRegenerate.mockReset();
    removeTask("draft-c1");
  });

  it("generates the draft and refreshes on success", async () => {
    mockedRegenerate.mockResolvedValue({ ok: true });
    render(<GenerateDraftButton conversationId="c1" />);
    expect(screen.getByTestId("generate-draft")).toHaveTextContent("Generate reply");

    fireEvent.click(screen.getByTestId("generate-draft"));

    await waitFor(() =>
      expect(mockedRegenerate).toHaveBeenCalledWith("c1", "warm_professional"),
    );
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("surfaces the error and does not refresh on failure", async () => {
    mockedRegenerate.mockResolvedValue({
      ok: false,
      error: "No active profile to ground the draft.",
    });
    render(<GenerateDraftButton conversationId="c1" />);

    fireEvent.click(screen.getByTestId("generate-draft"));

    expect(await screen.findByTestId("generate-draft-error")).toHaveTextContent(
      "No active profile",
    );
    expect(refresh).not.toHaveBeenCalled();
  });
});
