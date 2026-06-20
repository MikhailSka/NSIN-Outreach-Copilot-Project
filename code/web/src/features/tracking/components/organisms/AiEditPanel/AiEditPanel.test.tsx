import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { applyAiEdit, proposeAiEdit } from "../../../api/tracking.actions";
import type { PatchOp } from "../../../types/tracking.types";

import { AiEditPanel } from "./AiEditPanel";

vi.mock("../../../api/tracking.actions", () => ({
  proposeAiEdit: vi.fn(),
  applyAiEdit: vi.fn(),
}));

const { refreshSpy } = vi.hoisted(() => ({ refreshSpy: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: refreshSpy, push: vi.fn() }),
}));

const mockedPropose = vi.mocked(proposeAiEdit);
const mockedApply = vi.mocked(applyAiEdit);

const samplePatch: PatchOp[] = [
  {
    target: "brief",
    op: "set",
    field: "company_summary",
    before: "An old summary.",
    after: "A crisp new summary.",
  },
];

describe("AiEditPanel", () => {
  beforeEach(() => {
    mockedPropose.mockReset();
    mockedApply.mockReset();
    refreshSpy.mockReset();
  });

  it("renders the instruction + context fields and a disabled submit until an instruction is typed", async () => {
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    expect(screen.getByTestId("ai-edit-instruction")).toBeInTheDocument();
    expect(screen.getByTestId("ai-edit-context")).toBeInTheDocument();
    expect(screen.getByTestId("ai-edit-submit")).toBeDisabled();

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    expect(screen.getByTestId("ai-edit-submit")).toBeEnabled();
  });

  it("proposes and previews a patch (before/after per op)", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    await user.click(screen.getByTestId("ai-edit-submit"));

    await waitFor(() => expect(mockedPropose).toHaveBeenCalledTimes(1));
    expect(mockedPropose.mock.calls[0][0]).toBe("conv-1");
    expect(mockedPropose.mock.calls[0][1].instruction).toBe("tighten the summary");

    // Preview renders both the before and the after of the op.
    expect(await screen.findByTestId("ai-edit-preview")).toBeInTheDocument();
    expect(screen.getByTestId("ai-edit-op-0-before")).toHaveTextContent("An old summary.");
    expect(screen.getByTestId("ai-edit-op-0-after")).toHaveTextContent("A crisp new summary.");
    expect(screen.getByTestId("ai-edit-op-0-target")).toHaveTextContent(/company summary/i);
  });

  it("sends the optional context when provided", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "use this");
    await user.type(screen.getByTestId("ai-edit-context"), "https://acme.com/jobs/1");
    await user.click(screen.getByTestId("ai-edit-submit"));

    await waitFor(() => expect(mockedPropose).toHaveBeenCalledTimes(1));
    expect(mockedPropose.mock.calls[0][1].context).toBe("https://acme.com/jobs/1");
  });

  it("does not apply anything until the user confirms", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    await user.click(screen.getByTestId("ai-edit-submit"));

    await screen.findByTestId("ai-edit-preview");
    // Proposed but NOT confirmed: apply must not have been called.
    expect(mockedApply).not.toHaveBeenCalled();
    expect(refreshSpy).not.toHaveBeenCalled();
  });

  it("confirm calls applyAiEdit with the proposed patch and refreshes", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    mockedApply.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    await user.click(screen.getByTestId("ai-edit-submit"));

    await user.click(await screen.findByTestId("ai-edit-confirm"));

    await waitFor(() => expect(mockedApply).toHaveBeenCalledTimes(1));
    expect(mockedApply.mock.calls[0][0]).toBe("conv-1");
    expect(mockedApply.mock.calls[0][1]).toEqual(samplePatch);
    await waitFor(() => expect(refreshSpy).toHaveBeenCalled());
    expect(await screen.findByTestId("ai-edit-applied")).toBeInTheDocument();
  });

  it("shows the refusal reason and offers NO confirm when grounded=false", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: {
        grounded: false,
        refusalReason: "That would change the profile, which is off-limits.",
        proposedPatch: [],
      },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "rewrite my CV");
    await user.click(screen.getByTestId("ai-edit-submit"));

    expect(await screen.findByTestId("ai-edit-refusal-reason")).toHaveTextContent(
      "off-limits",
    );
    // A refusal must not offer an apply path, and must not call apply.
    expect(screen.queryByTestId("ai-edit-confirm")).not.toBeInTheDocument();
    expect(screen.queryByTestId("ai-edit-preview")).not.toBeInTheDocument();
    expect(mockedApply).not.toHaveBeenCalled();
  });

  it("discard clears the proposed patch without applying", async () => {
    mockedPropose.mockResolvedValue({
      ok: true,
      proposal: { grounded: true, refusalReason: null, proposedPatch: samplePatch },
    });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    await user.click(screen.getByTestId("ai-edit-submit"));

    await user.click(await screen.findByTestId("ai-edit-discard"));

    await waitFor(() =>
      expect(screen.queryByTestId("ai-edit-preview")).not.toBeInTheDocument(),
    );
    expect(mockedApply).not.toHaveBeenCalled();
    expect(refreshSpy).not.toHaveBeenCalled();
  });

  it("surfaces a hard error when the propose action fails", async () => {
    mockedPropose.mockResolvedValue({ ok: false, error: "Could not reach the backend." });
    const user = userEvent.setup();
    render(<AiEditPanel conversationId="conv-1" />);

    await user.type(screen.getByTestId("ai-edit-instruction"), "tighten the summary");
    await user.click(screen.getByTestId("ai-edit-submit"));

    expect(await screen.findByTestId("ai-edit-error")).toHaveTextContent("Could not reach");
    expect(screen.queryByTestId("ai-edit-preview")).not.toBeInTheDocument();
  });
});
