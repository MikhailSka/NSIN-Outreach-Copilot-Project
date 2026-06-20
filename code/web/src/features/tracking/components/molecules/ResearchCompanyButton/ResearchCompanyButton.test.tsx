import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { researchCompany } from "../../../api/tracking.actions";

import { ResearchCompanyButton } from "./ResearchCompanyButton";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

vi.mock("../../../api/tracking.actions", () => ({ researchCompany: vi.fn() }));

const mockedResearch = vi.mocked(researchCompany);

describe("ResearchCompanyButton", () => {
  beforeEach(() => {
    refresh.mockReset();
    mockedResearch.mockReset();
  });

  it("explains research is a separate step and renders the button", () => {
    render(<ResearchCompanyButton conversationId="c1" />);
    expect(screen.getByTestId("brief-empty")).toHaveTextContent(/separate step/i);
    expect(screen.getByTestId("research-menu-run")).toHaveTextContent(/research company/i);
  });

  it("runs research and refreshes on success", async () => {
    mockedResearch.mockResolvedValue({
      ok: true,
      outcome: {
        conversationId: "c1",
        hasExtraction: true,
        hasBrief: true,
        hasDraft: false,
        errors: [],
      },
    });
    const user = userEvent.setup();
    render(<ResearchCompanyButton conversationId="c1" />);

    await user.click(screen.getByTestId("research-menu-run"));

    await waitFor(() => expect(mockedResearch).toHaveBeenCalledWith("c1", null));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("surfaces a 'analyze first' error without refreshing", async () => {
    mockedResearch.mockResolvedValue({
      ok: false,
      error: "Analyze the conversation first, then research the company.",
    });
    const user = userEvent.setup();
    render(<ResearchCompanyButton conversationId="c1" />);

    await user.click(screen.getByTestId("research-menu-run"));

    expect(await screen.findByTestId("research-error")).toHaveTextContent(
      /analyze the conversation first/i,
    );
    expect(refresh).not.toHaveBeenCalled();
  });
});
