"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Field } from "@/shared/components/ui/Field";
import { Input } from "@/shared/components/ui/Input";
import { Select, type SelectOption } from "@/shared/components/ui/Select";
import { Textarea } from "@/shared/components/ui/Textarea";

import { pasteMessage } from "../../../api/intake.actions";
import type { MessageSource } from "../../../types/intake.types";

type Status =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "saved"; conversationId: string }
  | { kind: "error"; message: string };

const sourceOptions: SelectOption[] = [
  { value: "linkedin", label: "LinkedIn" },
  { value: "email", label: "Email" },
  { value: "other", label: "Other" },
];

/** Today's date as YYYY-MM-DD in the user's local zone — the date picker default. */
function todayIso(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function PasteForm() {
  const [body, setBody] = useState("");
  const [source, setSource] = useState<MessageSource>("linkedin");
  const [senderName, setSenderName] = useState("");
  const [senderEmail, setSenderEmail] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  // FR-03 source date: defaults to today, user-overridable (e.g. back-dating a paste).
  const [messageDate, setMessageDate] = useState<string>(todayIso());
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
      messageDate: messageDate.trim() ? messageDate.trim() : undefined,
    });

    if (result.ok) {
      setStatus({ kind: "saved", conversationId: result.conversationId });
    } else {
      setStatus({ kind: "error", message: result.error });
    }
  }

  return (
    <form data-testid="paste-form" onSubmit={handleSubmit} className="space-y-5">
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

      <div className="grid gap-4 sm:grid-cols-2">
        <Field htmlFor="paste-source" label="Source">
          <Select
            data-testid="paste-source"
            aria-label="Source"
            value={source}
            onChange={(value) => setSource(value as MessageSource)}
            options={sourceOptions}
          />
        </Field>

        <Field
          htmlFor="paste-date"
          label="Date received"
          hint="Defaults to today — set it back if you're pasting an older message."
        >
          <Input
            id="paste-date"
            data-testid="paste-date"
            type="date"
            value={messageDate}
            onChange={(e) => setMessageDate(e.target.value)}
          />
        </Field>
      </div>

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

      <div className="flex items-center gap-3">
        <Button type="submit" data-testid="paste-submit" disabled={!canSubmit}>
          {status.kind === "saving" ? "Saving…" : "Save message"}
        </Button>
        {status.kind === "saved" ? (
          <span data-testid="paste-success" className="text-sm font-medium text-good">
            Saved. Conversation: <span className="font-mono">{status.conversationId}</span>
          </span>
        ) : null}
        {status.kind === "error" ? (
          <span data-testid="paste-error" className="text-sm text-bad">
            {status.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}
