"use client";

import { useState } from "react";

import { Button } from "@/shared/components/ui/Button";

/**
 * A small disclosure that explains how to obtain a free-tier Gemini API key.
 * Sits under the Gemini key input so a user without a key can self-serve one
 * (Google AI Studio → Create API key) without leaving the settings page. The
 * toggle is a bordered button with a help icon + rotating chevron so it reads as
 * an interactive control, not plain text. No props: it owns only its open state.
 */
export function GeminiKeyHelp() {
  const [open, setOpen] = useState(false);

  return (
    <div className="space-y-2">
      <Button
        type="button"
        variant="secondary"
        data-testid="gemini-key-help-toggle"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="px-2.5 py-1.5 text-xs"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="h-4 w-4 text-accent"
        >
          <path
            fillRule="evenodd"
            d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.94 6.94a1.5 1.5 0 112.32 1.86c-.36.43-.76.7-1.01.95-.2.2-.25.34-.25.75a.75.75 0 01-1.5 0c0-.74.27-1.22.6-1.55.27-.27.5-.42.66-.6a.5.5 0 10-.77-.63.75.75 0 01-1.3-.74l.25.01zM10 13a.875.875 0 100 1.75.875.875 0 000-1.75z"
            clipRule="evenodd"
          />
        </svg>
        How do I get a Gemini API key?
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          className={`h-4 w-4 text-muted-soft transition-transform ${
            open ? "rotate-180" : ""
          }`}
        >
          <path d="M6 8l4 4 4-4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </Button>

      {open ? (
        <div
          data-testid="gemini-key-help-panel"
          className="glass space-y-2 rounded-[14px] p-4 text-xs text-muted"
        >
          <ol className="list-decimal space-y-1 pl-4">
            <li>Go to Google AI Studio and sign in with a Google account.</li>
            <li>
              Open &ldquo;Get API key&rdquo; &rarr; &ldquo;Create API key&rdquo;.
            </li>
            <li>
              Copy the key (starts with{" "}
              <code className="rounded-[8px] bg-inset px-1.5 py-0.5 font-mono text-fg">
                AIza…
              </code>
              ) and paste it below, then Save.
            </li>
            <li>Free-tier keys work; no billing needed to start.</li>
          </ol>
          <a
            href="https://aistudio.google.com/app/apikey"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex font-medium text-accent-text hover:text-accent"
          >
            Open Google AI Studio &rarr;
          </a>
        </div>
      ) : null}
    </div>
  );
}
