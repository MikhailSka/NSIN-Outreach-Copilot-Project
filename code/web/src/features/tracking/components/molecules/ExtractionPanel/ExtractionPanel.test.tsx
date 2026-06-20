import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { editExtraction } from "../../../api/tracking.actions";
import type { Extraction } from "../../../types/tracking.types";

import { ExtractionPanel } from "./ExtractionPanel";

vi.mock("../../../api/tracking.actions", () => ({
  editExtraction: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }),
}));

const mockedEdit = vi.mocked(editExtraction);

const baseExtraction: Extraction = {
  id: "ext-1",
  conversationId: "conv-1",
  hiringCompany: null,
  recruiterCompany: "Acme Talent",
  isViaAgency: true,
  roleTitle: "Solutions Architect",
  recruiterName: "Jane Recruiter",
  seniority: "senior",
  employmentType: "perm",
  location: "Warsaw",
  remote: "hybrid",
  compensation: "20k PLN",
  techStack: ["Azure", "Terraform"],
  keyPoints: ["Cloud migration"],
  jobUrl: null,
  summary: "A cloud architect role.",
  confidence: {},
  editedByUser: false,
};

describe("ExtractionPanel", () => {
  beforeEach(() => {
    mockedEdit.mockReset();
    mockedEdit.mockResolvedValue({ ok: true });
  });

  it("shows an empty state when there is no extraction", () => {
    render(<ExtractionPanel conversationId="conv-1" extraction={null} />);
    expect(screen.getByTestId("extraction-empty")).toBeInTheDocument();
  });

  it("renders extracted fields and a tech-stack list", () => {
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);
    const panel = screen.getByTestId("extraction-panel");
    expect(panel).toHaveTextContent("Solutions Architect");
    expect(panel).toHaveTextContent("Jane Recruiter");
    expect(panel).toHaveTextContent("Azure");
  });

  it("does not show an edited marker when editedByUser is false", () => {
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);
    expect(screen.queryByTestId("extraction-edited-badge")).not.toBeInTheDocument();
  });

  it("shows an edited marker when editedByUser is true", () => {
    render(
      <ExtractionPanel
        conversationId="conv-1"
        extraction={{ ...baseExtraction, editedByUser: true }}
      />,
    );
    expect(screen.getByTestId("extraction-edited-badge")).toBeInTheDocument();
  });

  it("opens an edit form and PATCHes only the changed fields", async () => {
    const user = userEvent.setup();
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);

    await user.click(screen.getByTestId("edit-extraction"));

    const company = screen.getByTestId("extraction-hiring-company");
    await user.clear(company);
    await user.type(company, "Acme Corp");
    await user.click(screen.getByTestId("extraction-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit.mock.calls[0][0]).toBe("conv-1");
    const fields = mockedEdit.mock.calls[0][1];
    expect(fields.hiringCompany).toBe("Acme Corp");
    // Unchanged fields are not sent.
    expect(fields).not.toHaveProperty("roleTitle");
  });

  it("sends tech stack as an array parsed from the comma list", async () => {
    const user = userEvent.setup();
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);

    await user.click(screen.getByTestId("edit-extraction"));
    const stack = screen.getByTestId("extraction-tech-stack");
    await user.clear(stack);
    await user.type(stack, "Go, Kubernetes, AWS");
    await user.click(screen.getByTestId("extraction-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit.mock.calls[0][1].techStack).toEqual(["Go", "Kubernetes", "AWS"]);
  });

  it("surfaces an error from a failed edit", async () => {
    mockedEdit.mockResolvedValue({ ok: false, error: "Could not save the details (500)." });
    const user = userEvent.setup();
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);

    await user.click(screen.getByTestId("edit-extraction"));
    const company = screen.getByTestId("extraction-hiring-company");
    await user.type(company, "Acme Corp");
    await user.click(screen.getByTestId("extraction-save"));

    expect(await screen.findByTestId("extraction-error")).toHaveTextContent("Could not save");
  });

  it("lets the user fix an Unknown company by hand", async () => {
    const user = userEvent.setup();
    render(<ExtractionPanel conversationId="conv-1" extraction={baseExtraction} />);

    await user.click(screen.getByTestId("edit-extraction"));
    const form = screen.getByTestId("extraction-form");
    const company = within(form).getByTestId("extraction-hiring-company");
    await user.type(company, "Brownells Europe");
    await user.click(screen.getByTestId("extraction-save"));

    await waitFor(() => expect(mockedEdit).toHaveBeenCalledTimes(1));
    expect(mockedEdit.mock.calls[0][1].hiringCompany).toBe("Brownells Europe");
  });
});
