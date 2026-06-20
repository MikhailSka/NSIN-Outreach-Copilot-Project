"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Badge } from "@/shared/components/ui/Badge";
import { Button } from "@/shared/components/ui/Button";
import { publicApiUrl } from "@/shared/lib/api";

import { disconnectGmail, runGmailPoll } from "../../../api/settings.actions";
import type { GmailPollResult, Settings } from "../../../types/settings.types";

interface GmailSettingsProps {
  settings: Settings;
  /** Set from the OAuth redirect back (`?gmail=connected|error`). */
  connectFeedback?: "connected" | "error" | null;
}

type PollState =
  | { kind: "idle" }
  | { kind: "polling" }
  | { kind: "done"; result: GmailPollResult };

const REDIRECT_URI = publicApiUrl("/settings/gmail/callback");

/**
 * FR-02 Gmail connect surface (read-only, ADR-013). The OAuth client is configured
 * once via the environment (`GMAIL_OAUTH_CLIENT_ID` / `_SECRET`), so this is a pure
 * **Connect Gmail** button: click → Google consent → the app stores the token and
 * auto-capture works. Disconnect clears it; paste intake (FR-03) always works.
 */
export function GmailSettings({ settings, connectFeedback }: GmailSettingsProps) {
  const router = useRouter();
  const [disconnecting, setDisconnecting] = useState(false);
  const [pollState, setPollState] = useState<PollState>({ kind: "idle" });

  function handleConnect() {
    // Full-page navigation into the Google consent flow (back to /settings after).
    window.location.href = publicApiUrl("/settings/gmail/authorize");
  }

  async function handleDisconnect() {
    setDisconnecting(true);
    await disconnectGmail();
    router.refresh();
    setDisconnecting(false);
  }

  async function handlePoll() {
    setPollState({ kind: "polling" });
    const result = await runGmailPoll();
    setPollState({ kind: "done", result });
  }

  return (
    <div data-testid="gmail-settings" className="space-y-4 text-sm">
      <div className="flex flex-wrap items-center gap-2 text-muted">
        <span>Status:</span>
        {settings.gmailConnected ? (
          <Badge tone="green" data-testid="gmail-status">
            Connected
          </Badge>
        ) : settings.gmailClientSet ? (
          <Badge tone="amber" data-testid="gmail-status">
            Not connected
          </Badge>
        ) : (
          <Badge tone="slate" data-testid="gmail-status">
            Not configured
          </Badge>
        )}
      </div>

      {connectFeedback === "connected" ? (
        <p data-testid="gmail-connected-msg" className="text-sm font-medium text-good">
          Gmail connected — auto-capture is on.
        </p>
      ) : null}
      {connectFeedback === "error" ? (
        <p data-testid="gmail-error-msg" className="text-sm text-bad">
          Couldn&apos;t connect Gmail. Check the OAuth client + redirect URI and try again.
        </p>
      ) : null}

      <p className="leading-relaxed text-muted">
        Read-only Gmail auto-capture is{" "}
        <span className="font-medium text-fg-soft">optional</span>. Paste intake is
        the primary way to add a recruiter message and always works.
      </p>

      {settings.gmailConnected ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            type="button"
            variant="secondary"
            data-testid="gmail-poll"
            onClick={handlePoll}
            disabled={pollState.kind === "polling"}
          >
            {pollState.kind === "polling" ? "Checking…" : "Check / Poll now"}
          </Button>
          <Button
            type="button"
            variant="destructive"
            data-testid="gmail-disconnect"
            onClick={handleDisconnect}
            disabled={disconnecting}
          >
            {disconnecting ? "Disconnecting…" : "Disconnect"}
          </Button>
        </div>
      ) : settings.gmailClientSet ? (
        <Button type="button" data-testid="gmail-connect" onClick={handleConnect}>
          Connect Gmail
        </Button>
      ) : (
        <div
          data-testid="gmail-not-configured"
          className="glass space-y-3 rounded-[14px] p-4"
        >
          <p className="text-fg-soft">
            The Gmail OAuth client isn&apos;t configured. Set{" "}
            <code className="rounded-[8px] bg-inset px-1.5 py-0.5 font-mono text-[0.95em]">GMAIL_OAUTH_CLIENT_ID</code>{" "}
            and{" "}
            <code className="rounded-[8px] bg-inset px-1.5 py-0.5 font-mono text-[0.95em]">GMAIL_OAUTH_CLIENT_SECRET</code>{" "}
            in <code className="rounded-[8px] bg-inset px-1.5 py-0.5 font-mono text-[0.95em]">code/.env</code>, then
            restart — the <strong>Connect Gmail</strong> button appears here.
          </p>
          <details className="text-xs text-fg-soft">
            <summary className="cursor-pointer font-medium text-fg-soft">
              One-time Google setup
            </summary>
            <ol className="mt-2 list-decimal space-y-1 pl-4 leading-relaxed">
              <li>
                Google Cloud Console → enable the <strong>Gmail API</strong> and
                configure the OAuth consent screen (add yourself as a test user).
              </li>
              <li>
                Create an OAuth client of type <strong>Web application</strong> with this
                authorized redirect URI:
                <code className="ml-1 break-all rounded-[8px] bg-inset px-1.5 py-0.5 font-mono text-[0.95em]">
                  {REDIRECT_URI}
                </code>
              </li>
              <li>
                Put its <strong>Client ID</strong> + <strong>Client secret</strong> into
                the two env vars above and restart.
              </li>
            </ol>
          </details>
        </div>
      )}

      {pollState.kind === "done" ? (
        <p
          data-testid="gmail-poll-result"
          className={`text-sm font-medium ${pollState.result.ok ? "text-good" : "text-warn"}`}
        >
          {pollState.result.ok
            ? `Captured ${pollState.result.body.captured} · discarded ${pollState.result.body.discarded} · skipped ${pollState.result.body.skipped}.`
            : pollState.result.body.detail}
        </p>
      ) : null}
    </div>
  );
}
