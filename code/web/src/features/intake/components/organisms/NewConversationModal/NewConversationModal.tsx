"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Modal } from "@/shared/components/ui/Modal";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Textarea } from "@/shared/components/ui/Textarea";

import { pasteMessage } from "../../../api/intake.actions";
import type { MessageSource } from "../../../types/intake.types";

interface NewConversationModalProps {
  open: boolean;
  onClose: () => void;
}

type Status =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "error"; message: string };

const sourceOptions: SelectOption[] = [
  { value: "linkedin", label: "LinkedIn" },
  { value: "email", label: "Email" },
  { value: "other", label: "Other" },
];

/**
 * FR-03 manual intake as a modal. Pastes an inbound message via the existing
 * `pasteMessage` Server Action and, on success, navigates to the new
 * conversation's detail route. Errors are surfaced inline; the modal stays open.
 */
export function NewConversationModal({ open, onClose }: NewConversationModalProps) {
  const router = useRouter();
  const [body, setBody] = useState("");
  const [source, setSource] = useState<MessageSource>("linkedin");
  const [senderName, setSenderName] = useState("");
  const [senderEmail, setSenderEmail] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  const canSubmit = body.trim().length > 0 && status.kind !== "saving";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (body.trim().length === 0) return;

    setStatus({ kind: "saving" });
    const result = await pasteMessage({
      body,
      source,
      senderName: senderName.trim() ? senderName.trim() : undefined,
      senderEmail: senderEmail.trim() ? senderEmail.trim() : undefined,
      jobUrl: jobUrl.trim() ? jobUrl.trim() : undefined,
    });

    if (result.ok) {
      router.push(`/conversations/${result.conversationId}`);
    } else {
      setStatus({ kind: "error", message: result.error });
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="New conversation">
      <form
        data-testid="new-conversation-modal"
        onSubmit={handleSubmit}
        className="space-y-5"
      >
        <Field
          htmlFor="paste-body"
          label="Message"
          hint="Paste the recruiter's message exactly as you received it."
        >
          <Textarea
            id="paste-body"
            data-testid="paste-body"
            rows={8}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Hi Mikhail, I came across your profile…"
          />
        </Field>

        <Field htmlFor="paste-source" label="Source">
          <Select
            data-testid="paste-source"
            aria-label="Source"
            value={source}
            onChange={(value) => setSource(value as MessageSource)}
            options={sourceOptions}
          />
        </Field>

        <div className="grid gap-4 sm:grid-cols-2">
          <Field htmlFor="paste-sender-name" label="Sender name (optional)">
            <Input
              id="paste-sender-name"
              data-testid="paste-sender-name"
              value={senderName}
              onChange={(e) => setSenderName(e.target.value)}
              placeholder="Jane Recruiter"
            />
          </Field>
          <Field htmlFor="paste-sender-email" label="Sender email (optional)">
            <Input
              id="paste-sender-email"
              data-testid="paste-sender-email"
              type="email"
              value={senderEmail}
              onChange={(e) => setSenderEmail(e.target.value)}
              placeholder="jane@acme.com"
            />
          </Field>
        </div>

        <Field htmlFor="paste-job-url" label="Job URL (optional)">
          <Input
            id="paste-job-url"
            data-testid="paste-job-url"
            type="url"
            value={jobUrl}
            onChange={(e) => setJobUrl(e.target.value)}
            placeholder="https://…"
          />
        </Field>

        <div className="flex items-center justify-end gap-3">
          {status.kind === "error" ? (
            <span data-testid="paste-error" className="mr-auto text-sm text-bad">
              {status.message}
            </span>
          ) : null}
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" data-testid="paste-submit" disabled={!canSubmit}>
            {status.kind === "saving" ? "Starting…" : "Start conversation"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
