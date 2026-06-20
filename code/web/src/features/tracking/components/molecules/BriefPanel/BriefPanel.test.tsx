import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { editBrief } from "../../../api/tracking.actions";
import type { Brief } from "../../../types/tracking.types";

import { BriefPanel } from "./BriefPanel";

vi.mock("../../../api/tracking.actions", () => ({
  editBrief: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedEdit = vi.mocked(editBrief);

const baseBrief: Brief = {
  id: "brief-1",
  conversationId: "conv-1",
  researchedCompany: "Acme Corp",
  companySummary: "A logistics SaaS company.",
  companySize: "200-500",
  news: ["Series B raised"],
  sources: [{ title: "Crunchbase", url: "https://example.com" }],
  positionSourceUrl: null,
  positionRequirements: ["Azure", "Terraform"],
  positionResponsibilities: ["Lead migrations"],
  relevanceNotes: "Strong fit.",
  fitFlags: [],
  generatedAt: "2026-06-01T00:00:00Z",
};

describe("BriefPanel", () => {
  beforeEach(() => {
    mockedEdit.mockReset();
    mockedEdit.mockResolvedValue({ ok: true });
  });

  it("shows the on-demand research affordance when there is no brief", () => {
    render(<BriefPanel conversationId="conv-1" brief={null} />);
    expect(screen.getByTestId("brief-empty")).toHaveTextContent(/research/i);
    expect(screen.getByTestId("research-menu-run")).toBeInTheDocument();
  });

  it("renders the brief read view with company and requirements", () => {
    render(<BriefPanel conversationId="conv-1" brief={baseBrief} />);
    const panel = screen.getByTestId("brief-panel");
    expect(panel).toHaveTextContent("Acme Corp");
    expect(panel).toHaveTextContent("A logistics SaaS company.");
    expect(panel).toHaveTextContent("Azure");
    expect(panel).toHaveTextContent("Lead migrations");
  });

  it("PATCHes only the changed fields", async () => {
    const user = userEvent.setup();
    render(<BriefPanel conversationId="conv-1" brief={baseBrief} />);

    await user.click(screen.getByTestId("edit-brief"));
    const form = screen.getByTestId("brief-form");

    const summary = within(form).getByTestId("brief-company-summary");
    await user.clear(summary);
    await user.type(summary, "An updated summary.");
    await user.click(screen.getByTestId("brief-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit.mock.calls[0][0]).toBe("conv-1");
    const fields = mockedEdit.mock.calls[0][1];
    expect(fields.companySummary).toBe("An updated summary.");
    // Unchanged fields are not sent.
    expect(fields).not.toHaveProperty("companySize");
    expect(fields).not.toHaveProperty("news");
  });

  it("sends a list field as an array parsed from the text input", async () => {
    const user = userEvent.setup();
    render(<BriefPanel conversationId="conv-1" brief={baseBrief} />);

    await user.click(screen.getByTestId("edit-brief"));
    const reqs = screen.getByTestId("brief-position-requirements");
    await user.clear(reqs);
    await user.type(reqs, "Go, Kubernetes, AWS");
    await user.click(screen.getByTestId("brief-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit.mock.calls[0][1].positionRequirements).toEqual([
      "Go",
      "Kubernetes",
      "AWS",
    ]);
  });

  it("returns to the read view after a successful save", async () => {
    const user = userEvent.setup();
    render(<BriefPanel conversationId="conv-1" brief={baseBrief} />);

    await user.click(screen.getByTestId("edit-brief"));
    const summary = screen.getByTestId("brief-company-summary");
    await user.clear(summary);
    await user.type(summary, "Changed.");
    await user.click(screen.getByTestId("brief-save"));

    await waitFor(() => expect(screen.getByTestId("brief-panel")).toBeInTheDocument());
    expect(screen.queryByTestId("brief-form")).not.toBeInTheDocument();
  });

  it("surfaces an error from a failed edit", async () => {
    mockedEdit.mockResolvedValue({ ok: false, error: "Could not save the brief (500)." });
    const user = userEvent.setup();
    render(<BriefPanel conversationId="conv-1" brief={baseBrief} />);

    await user.click(screen.getByTestId("edit-brief"));
    const summary = screen.getByTestId("brief-company-summary");
    await user.clear(summary);
    await user.type(summary, "Changed.");
    await user.click(screen.getByTestId("brief-save"));

    expect(await screen.findByTestId("brief-error")).toHaveTextContent("Could not save");
  });
});
