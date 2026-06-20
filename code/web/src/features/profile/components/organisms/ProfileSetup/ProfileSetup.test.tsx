import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { Document, Goals } from "../../../types/profile.types";

import { ProfileSetup } from "./ProfileSetup";

// Mock the client leaves so this organism test stays focused on composition.
vi.mock("../../molecules/DocumentList", () => ({
  DocumentList: ({ documents }: { documents: Document[] }) => (
    <div data-testid="mock-document-list" data-count={documents.length} />
  ),
}));
vi.mock("../../molecules/DocumentUpload", () => ({
  DocumentUpload: () => <div data-testid="mock-document-upload" />,
}));
vi.mock("../../molecules/GoalsForm", () => ({
  GoalsForm: () => <div data-testid="mock-goals-form" />,
}));

const goals: Goals = {
  id: "g1",
  targetRoles: [],
  avoidRoles: [],
  priorities: [],
  dealBreakers: [],
  allowStrategicExceptions: false,
  notes: null,
  updatedAt: "2026-01-01T00:00:00Z",
};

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
];

describe("ProfileSetup", () => {
  it("renders a 'Your documents' section with the document list and upload control", () => {
    render(<ProfileSetup documents={documents} goals={goals} />);

    expect(screen.getByText(/your documents/i)).toBeInTheDocument();
    expect(screen.getByTestId("mock-document-list")).toHaveAttribute("data-count", "1");
    expect(screen.getByTestId("mock-document-upload")).toBeInTheDocument();
  });

  it("states that at least one document (the CV) is required and that all documents ground the AI", () => {
    render(<ProfileSetup documents={documents} goals={goals} />);

    const note = screen.getByTestId("documents-requirement-note");
    expect(note).toHaveTextContent(/at least one document/i);
    expect(note).toHaveTextContent(/cv/i);
    expect(note).toHaveTextContent(/ground/i);
  });

  it("renders the goals form", () => {
    render(<ProfileSetup documents={documents} goals={goals} />);

    expect(screen.getByTestId("mock-goals-form")).toBeInTheDocument();
  });
});
