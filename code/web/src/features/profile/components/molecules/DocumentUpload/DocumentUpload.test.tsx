import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { uploadDocument } from "../../../api/profile.actions";

import { DocumentUpload } from "./DocumentUpload";

vi.mock("../../../api/profile.actions", () => ({
  uploadDocument: vi.fn(),
}));

const mockedUploadDocument = vi.mocked(uploadDocument);

describe("DocumentUpload", () => {
  beforeEach(() => {
    mockedUploadDocument.mockReset();
    mockedUploadDocument.mockResolvedValue({ ok: true });
  });

  it("renders a file input, a doc-type select and an upload button", () => {
    render(<DocumentUpload />);

    expect(screen.getByTestId("document-file-input")).toBeInTheDocument();
    expect(screen.getByTestId("document-type-select")).toBeInTheDocument();
    expect(screen.getByTestId("document-upload-submit")).toBeInTheDocument();
  });

  it("offers CV, Cover letter and Other as document types", () => {
    render(<DocumentUpload />);

    fireEvent.click(screen.getByTestId("document-type-select"));
    const labels = screen
      .getAllByRole("option")
      .map((o) => o.textContent?.trim());
    expect(labels).toEqual(expect.arrayContaining(["CV", "Cover letter", "Other"]));
  });

  it("disables upload until a file is chosen", async () => {
    const user = userEvent.setup();
    render(<DocumentUpload />);

    expect(screen.getByTestId("document-upload-submit")).toBeDisabled();

    const file = new File(["cv text"], "cv.md", { type: "text/markdown" });
    await user.upload(screen.getByTestId("document-file-input"), file);

    expect(screen.getByTestId("document-upload-submit")).toBeEnabled();
  });

  it("forwards the chosen file and the selected doc_type as FormData", async () => {
    const user = userEvent.setup();
    render(<DocumentUpload />);

    const file = new File(["cl text"], "cover.md", { type: "text/markdown" });
    await user.upload(screen.getByTestId("document-file-input"), file);
    fireEvent.click(screen.getByTestId("document-type-select"));
    fireEvent.mouseDown(screen.getByRole("option", { name: "Cover letter" }));
    await user.click(screen.getByTestId("document-upload-submit"));

    await waitFor(() => expect(mockedUploadDocument).toHaveBeenCalledTimes(1));
    const formData = mockedUploadDocument.mock.calls[0][0];
    expect(formData).toBeInstanceOf(FormData);
    expect(formData.get("doc_type")).toBe("cover_letter");
    const sent = formData.get("file");
    expect(sent).toBeInstanceOf(File);
    expect((sent as File).name).toBe("cover.md");
  });

  it("defaults the doc_type to cv", async () => {
    const user = userEvent.setup();
    render(<DocumentUpload />);

    const file = new File(["cv text"], "cv.md", { type: "text/markdown" });
    await user.upload(screen.getByTestId("document-file-input"), file);
    await user.click(screen.getByTestId("document-upload-submit"));

    await waitFor(() => expect(mockedUploadDocument).toHaveBeenCalledTimes(1));
    expect(mockedUploadDocument.mock.calls[0][0].get("doc_type")).toBe("cv");
  });

  it("shows a success message after a successful upload", async () => {
    const user = userEvent.setup();
    render(<DocumentUpload />);

    const file = new File(["cv text"], "cv.md", { type: "text/markdown" });
    await user.upload(screen.getByTestId("document-file-input"), file);
    await user.click(screen.getByTestId("document-upload-submit"));

    expect(await screen.findByTestId("document-upload-success")).toBeInTheDocument();
  });

  it("shows an error message when the upload fails", async () => {
    mockedUploadDocument.mockResolvedValue({ ok: false, error: "Upload failed (500)." });
    const user = userEvent.setup();
    render(<DocumentUpload />);

    const file = new File(["cv text"], "cv.md", { type: "text/markdown" });
    await user.upload(screen.getByTestId("document-file-input"), file);
    await user.click(screen.getByTestId("document-upload-submit"));

    expect(await screen.findByTestId("document-upload-error")).toHaveTextContent("Upload failed");
  });
});
