import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { deleteDocument } from "../../../api/profile.actions";
import type { Document } from "../../../types/profile.types";

import { DocumentList } from "./DocumentList";

vi.mock("../../../api/profile.actions", () => ({
  deleteDocument: vi.fn(),
}));

const mockedDeleteDocument = vi.mocked(deleteDocument);

const documents: Document[] = [
  {
    id: "doc-cv",
    filename: "cv.md",
    docType: "cv",
    format: "md",
    textLength: 90,
    isActive: true,
    parsedAt: "2026-06-01T00:00:00Z",
  },
  {
    id: "doc-cl",
    filename: "cover.md",
    docType: "cover_letter",
    format: "md",
    textLength: 70,
    isActive: true,
    parsedAt: "2026-06-01T00:00:00Z",
  },
];

describe("DocumentList", () => {
  beforeEach(() => {
    mockedDeleteDocument.mockReset();
    mockedDeleteDocument.mockResolvedValue({ ok: true });
  });

  it("renders one row per document with filename and a doc-type badge", () => {
    render(<DocumentList documents={documents} />);

    const cvRow = screen.getByTestId("document-row-doc-cv");
    expect(within(cvRow).getByText("cv.md")).toBeInTheDocument();
    expect(within(cvRow).getByTestId("document-type-badge")).toHaveTextContent(/cv/i);

    const clRow = screen.getByTestId("document-row-doc-cl");
    expect(within(clRow).getByText("cover.md")).toBeInTheDocument();
    expect(within(clRow).getByTestId("document-type-badge")).toHaveTextContent(/cover letter/i);
  });

  it("renders a Delete button for each document", () => {
    render(<DocumentList documents={documents} />);

    expect(screen.getByTestId("document-delete-doc-cv")).toBeInTheDocument();
    expect(screen.getByTestId("document-delete-doc-cl")).toBeInTheDocument();
  });

  it("calls deleteDocument with the row id when Delete is clicked", async () => {
    const user = userEvent.setup();
    render(<DocumentList documents={documents} />);

    await user.click(screen.getByTestId("document-delete-doc-cv"));

    await waitFor(() => expect(mockedDeleteDocument).toHaveBeenCalledTimes(1));
    expect(mockedDeleteDocument).toHaveBeenCalledWith("doc-cv");
  });

  it("shows an empty hint when there are no documents", () => {
    render(<DocumentList documents={[]} />);

    expect(screen.getByTestId("document-list-empty")).toBeInTheDocument();
    expect(screen.queryByTestId("document-row-doc-cv")).not.toBeInTheDocument();
  });
});
