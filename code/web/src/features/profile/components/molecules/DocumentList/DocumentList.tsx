"use client";

import { useState } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";

import { deleteDocument } from "../../../api/profile.actions";
import { docTypeLabels } from "../../../lib/labels";
import type { Document } from "../../../types/profile.types";

import type { DocumentListProps } from "./DocumentList.types";

interface RowProps {
  document: Document;
}

function DocumentRow({ document }: RowProps) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDelete() {
    setDeleting(true);
    setError(null);
    const result = await deleteDocument(document.id);
    if (!result.ok) {
      setDeleting(false);
      setError(result.error);
    }
    // On success the server action revalidates /setup and the row drops out.
  }

  return (
    <li
      data-testid={`document-row-${document.id}`}
      className="glass flex flex-wrap items-center justify-between gap-3 rounded-[14px] px-4 py-3"
    >
      <div className="flex min-w-0 items-center gap-3">
        <Badge data-testid="document-type-badge" tone={document.docType === "cv" ? "indigo" : "neutral"}>
          {docTypeLabels[document.docType]}
        </Badge>
        <span className="truncate font-medium text-fg">{document.filename}</span>
        <span className="text-xs text-muted">
          {document.format.toUpperCase()} · {document.textLength.toLocaleString()} chars
        </span>
      </div>
      <div className="flex items-center gap-2">
        {error ? (
          <span data-testid={`document-delete-error-${document.id}`} className="text-xs text-bad">
            {error}
          </span>
        ) : null}
        <Button
          type="button"
          variant="secondary"
          data-testid={`document-delete-${document.id}`}
          onClick={handleDelete}
          disabled={deleting}
        >
          {deleting ? "Deleting…" : "Delete"}
        </Button>
      </div>
    </li>
  );
}

/** Lists every uploaded grounding document with its type badge and a Delete button. */
export function DocumentList({ documents }: DocumentListProps) {
  if (documents.length === 0) {
    return (
      <p data-testid="document-list-empty" className="text-sm text-muted">
        No documents uploaded yet. Upload your CV below so drafts can be grounded in your background.
      </p>
    );
  }

  return (
    <ul data-testid="document-list" className="space-y-2">
      {documents.map((document) => (
        <DocumentRow key={document.id} document={document} />
      ))}
    </ul>
  );
}
