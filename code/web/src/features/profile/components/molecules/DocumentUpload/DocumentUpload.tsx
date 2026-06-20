"use client";

import { useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Select } from "@/shared/components/ui/Select";

import { uploadDocument } from "../../../api/profile.actions";
import { docTypeOptions } from "../../../lib/labels";
import type { DocType } from "../../../types/profile.types";

type Status =
  | { kind: "idle" }
  | { kind: "uploading" }
  | { kind: "uploaded"; filename: string }
  | { kind: "error"; message: string };

export function DocumentUpload() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [docType, setDocType] = useState<DocType>("cv");
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    setFileName(file ? file.name : null);
    setStatus({ kind: "idle" });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = inputRef.current?.files?.[0];
    if (!file) return;

    setStatus({ kind: "uploading" });
    const formData = new FormData();
    formData.append("file", file, file.name);
    formData.append("doc_type", docType);

    const result = await uploadDocument(formData);
    if (result.ok) {
      setStatus({ kind: "uploaded", filename: file.name });
      setFileName(null);
      if (inputRef.current) inputRef.current.value = "";
    } else {
      setStatus({ kind: "error", message: result.error });
    }
  }

  return (
    <form data-testid="document-upload-form" onSubmit={handleSubmit} className="space-y-4">
      <Field
        htmlFor="document-file-input"
        label="Add a document"
        hint="PDF, Markdown or plain text. Every document grounds the AI's drafts."
      >
        <input
          ref={inputRef}
          id="document-file-input"
          data-testid="document-file-input"
          type="file"
          accept=".pdf,.md,.markdown,.txt,application/pdf,text/markdown,text/plain"
          onChange={handleFileChange}
          className="block w-full text-sm text-fg-soft file:mr-4 file:cursor-pointer file:rounded-full file:border-0 file:bg-accent-bright file:px-[18px] file:py-2.5 file:text-sm file:font-semibold file:text-white file:shadow-[var(--shadow-accent)] hover:file:brightness-105"
        />
      </Field>

      <Field htmlFor="document-type-select" label="Document type">
        <Select
          data-testid="document-type-select"
          aria-label="Document type"
          value={docType}
          onChange={(value) => setDocType(value as DocType)}
          options={docTypeOptions.map((option) => ({
            value: option.value,
            label: option.label,
          }))}
        />
      </Field>

      <div className="flex items-center gap-3">
        <Button
          type="submit"
          data-testid="document-upload-submit"
          disabled={!fileName || status.kind === "uploading"}
        >
          {status.kind === "uploading" ? "Uploading…" : "Upload"}
        </Button>
        {status.kind === "uploaded" ? (
          <span data-testid="document-upload-success" className="text-sm font-medium text-good">
            Uploaded {status.filename}.
          </span>
        ) : null}
        {status.kind === "error" ? (
          <span data-testid="document-upload-error" className="text-sm text-bad">
            {status.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}
