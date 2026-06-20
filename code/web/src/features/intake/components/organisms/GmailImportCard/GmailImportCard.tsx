"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { InfoHint } from "@/shared/components/ui/InfoHint";

import {
  dedupeConversations,
  getImportStatus,
  importAnalyze,
  importLoad,
  importTriage,
} from "../../../api/intake.actions";
import {
  BACKFILL_DEPTHS,
  IMPORT_DEPTHS,
  type ImportCounts,
} from "../../../types/intake.types";

type Phase = "idle" | "loading" | "triaging" | "analyzing" | "done" | "error";

/**
 * Which surface this card is: the one-time first-sync history import, or the repeatable
 * "fetch more history" control shown after the first sync. They share all the staged
 * load→triage→analyze machinery; only the copy and the depth presets differ.
 */
export type ImportMode = "first-sync" | "more";

interface GmailImportCardProps {
  /** `"first-sync"` (default) or `"more"` for the post-backfill repeatable control. */
  mode?: ImportMode;
  /**
   * `"card"` (default) is the standalone dashboard card; `"modal"` renders bare
   * (no card chrome / title) for embedding inside the Fetch-more / Import modal.
   */
  variant?: "card" | "modal";
}

const MAX_IMPORT = 2000;

const ZERO: ImportCounts = {
  total: 0,
  pending: 0,
  relevant: 0,
  notRelevant: 0,
  analyzed: 0,
  done: false,
};

function pct(done: number, total: number): number {
  return total > 0 ? Math.round((done / total) * 100) : 0;
}

interface BarProps {
  label: string;
  value: number;
  detail: string;
  active: boolean;
  testId: string;
}

function ProgressRow({ label, value, detail, active, testId }: BarProps) {
  return (
    <div data-testid={testId}>
      <div className="mb-1 flex items-baseline justify-between text-xs">
        <span className={active ? "font-semibold text-accent-text" : "text-muted"}>
          {label}
        </span>
        <span className="tabular-nums text-muted">{detail}</span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-inset">
        <div
          className={`h-full rounded-full transition-all duration-300 ${active ? "accent-grad animate-pulse" : "bg-accent-soft-2"}`}
          style={{ width: `${active ? Math.max(value, 8) : value}%` }}
        />
      </div>
    </div>
  );
}

/**
 * FR-02 / ADR-014 staged history import. The user picks a depth; the card then drives
 * the three stages — Load → Triage → Analyze — in small batches, looping each and
 * advancing an accurate per-stage progress bar from the live counts. Because each
 * request is one bounded unit of work, it works on a slow local model (Ollama) or a
 * fast cloud one (Gemini); it just takes more or fewer seconds per batch. Partial
 * imports resume (re-entering continues from the rows that remain).
 *
 * Two modes (same machinery, different framing):
 * - `"first-sync"` (default): the one-time history import shown on the dashboard once
 *   Gmail is connected but never synced; offers 50 / 100 / 1000. On completion the
 *   cursor is set and this card gives way to Sync Gmail.
 * - `"more"`: the **repeatable**, **additive** "fetch more history" control shown AFTER
 *   the first sync; offers increments (+10 / +50 / +200). Each run targets
 *   `baseline + depth`, where `baseline` is what's already imported, so the staged load
 *   (most-recent-first, idempotent — already-imported threads are skipped) pulls the
 *   next `depth` OLDER threads and stops. Run it again to keep going deeper; nothing the
 *   user already has is re-fetched, re-analyzed, or duplicated.
 */
export function GmailImportCard({
  mode = "first-sync",
  variant = "card",
}: GmailImportCardProps) {
  const isModal = variant === "modal";
  const router = useRouter();
  const depths: readonly number[] = mode === "more" ? BACKFILL_DEPTHS : IMPORT_DEPTHS;
  const [phase, setPhase] = useState<Phase>("idle");
  const [counts, setCounts] = useState<ImportCounts>(ZERO);
  const [target, setTarget] = useState(0);
  // In "more" mode the import is **additive**: each run fetches `depth` NEW older
  // threads on top of whatever is already imported. `baseline` is that already-imported
  // count, captured on mount, so the backend target becomes `baseline + depth` (skip the
  // ones already tracked, pull the next N older). Stays 0 in first-sync mode, where the
  // depth is an absolute "import the last N" target.
  const [baseline, setBaseline] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [customValue, setCustomValue] = useState("");
  // Guards against the mount effect double-running (React strict mode) and against
  // overlapping runs.
  const running = useRef(false);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const status = await getImportStatus();
      if (cancelled || !status.ok) return;
      // Record the already-imported depth so "more" mode fetches additively on top of
      // it (target = baseline + depth).
      setBaseline(status.counts.total);
      // An import already in progress (rows staged, not finished) → offer to resume.
      if (status.counts.total > 0 && !status.counts.done) {
        setCounts(status.counts);
        setTarget(status.counts.total);
        setPhase("idle");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function processStages(start: ImportCounts): Promise<void> {
    let live = start;
    setPhase("triaging");
    while (live.pending > 0) {
      const t = await importTriage();
      if (!t.ok) {
        setError(t.error);
        setPhase("error");
        return;
      }
      live = t.counts;
      setCounts(live);
      // No row got a verdict but some remain → the AI provider is down / rate-limited.
      // Stop instead of looping forever; the import resumes when the user retries.
      if (t.processed === 0 && live.pending > 0) {
        setError(
          "The AI provider couldn't classify these right now (rate-limited or unavailable). " +
            "Wait a minute and Resume, or switch provider in Settings.",
        );
        setPhase("error");
        return;
      }
    }
    setPhase("analyzing");
    while (live.relevant > 0) {
      const a = await importAnalyze();
      if (!a.ok) {
        setError(a.error);
        setPhase("error");
        return;
      }
      live = a.counts;
      setCounts(live);
    }
    setCounts({ ...live, done: true });
    setPhase("done");
    // Unite any split conversations this import created (FR-11) — the same opportunity
    // arriving from different senders becomes one conversation. Best-effort: the import
    // already succeeded, so a dedupe hiccup must not surface as an error.
    await dedupeConversations();
    router.refresh();
  }

  async function runImport(depth: number): Promise<void> {
    if (running.current) return;
    running.current = true;
    setError(null);
    // "more" mode is additive: fetch `depth` NEW threads on top of the already-imported
    // `baseline`, so the backend (which loads most-recent-first and skips already-staged
    // threads) reaches the next `depth` OLDER ones and stops. First-sync uses the
    // absolute depth ("import the last N").
    const goal = mode === "more" ? baseline + depth : depth;
    setTarget(goal);
    setPhase("loading");
    try {
      let token: string | null = null;
      let loaded = 0;
      for (;;) {
        const r = await importLoad(goal, token);
        if (!r.ok) {
          setError(r.error);
          setPhase("error");
          return;
        }
        loaded = r.loaded;
        setCounts({ ...ZERO, total: loaded, pending: loaded });
        token = r.nextPageToken;
        if (r.done) break;
      }
      // Seed the stage loop from the real backend counts so already-analyzed baseline
      // rows aren't re-counted as pending — only the newly-loaded older rows are
      // triaged/analyzed (the baseline is left untouched).
      const after = await getImportStatus();
      const seed =
        after.ok && after.counts.total > 0
          ? after.counts
          : { ...ZERO, total: loaded, pending: loaded };
      await processStages(seed);
    } finally {
      running.current = false;
    }
  }

  async function resume(): Promise<void> {
    if (running.current) return;
    running.current = true;
    setError(null);
    try {
      await processStages(counts);
    } finally {
      running.current = false;
    }
  }

  const busy = phase === "loading" || phase === "triaging" || phase === "analyzing";
  const checked = counts.total - counts.pending;
  const relevantEver = counts.relevant + counts.analyzed;
  const customNumber = Number(customValue);
  const isValidCustom =
    Number.isInteger(customNumber) && customNumber >= 1 && customNumber <= MAX_IMPORT;
  // In "more" mode the Load bar tracks just the NEW slice (loaded/target minus the
  // baseline already imported); in first-sync mode it tracks the absolute totals.
  const newLoaded = Math.max(counts.total - baseline, 0);
  const newTarget = Math.max(target - baseline, 0);

  const explanation =
    mode === "more" ? (
      <>
        Already synced the recent ones — each fetch pulls the next slice of{" "}
        <span className="font-medium text-fg">older</span> recruiter emails on top of what
        you already have. Run it again to go further back; we skip anything already tracked,
        so nothing is duplicated.
      </>
    ) : (
      <>
        Pull your recent recruiter emails, then{" "}
        <span className="font-medium text-fg">Sync Gmail</span> keeps it current. We load
        them, triage what&apos;s relevant, then analyze those closely.
      </>
    );

  const actions =
    phase === "idle" && counts.total === 0 ? (
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        {depths.map((depth) => (
          <Button
            key={depth}
            type="button"
            variant="secondary"
            data-testid={`gmail-import-${depth}`}
            onClick={() => runImport(depth)}
          >
            {mode === "more" ? `+${depth} more` : `Last ${depth}`}
          </Button>
        ))}
        <span className="text-xs text-muted">or</span>
        <input
          type="number"
          min={1}
          max={MAX_IMPORT}
          inputMode="numeric"
          value={customValue}
          onChange={(event) => setCustomValue(event.target.value)}
          placeholder="N"
          aria-label="Custom number of conversations to import"
          data-testid="gmail-import-custom-input"
          className="w-20 rounded-full border border-line-strong bg-inset px-4 py-2.5 text-center text-sm text-fg placeholder:text-muted-soft focus-visible:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        />
        <Button
          type="button"
          data-testid="gmail-import-custom"
          disabled={!isValidCustom}
          onClick={() => runImport(customNumber)}
        >
          {mode === "more" ? "Fetch more" : "Import"}
        </Button>
      </div>
    ) : phase === "idle" && counts.total > 0 ? (
      <Button type="button" data-testid="gmail-import-resume" onClick={resume}>
        Resume import
      </Button>
    ) : null;

  return (
    <div
      data-testid="gmail-import-card"
      className={
        isModal
          ? "space-y-4"
          : "rounded-[18px] border border-line-strong bg-accent-soft px-5 py-4 backdrop-blur-md"
      }
    >
      {isModal ? (
        <>
          <p className="text-sm text-fg-soft">{explanation}</p>
          {actions}
        </>
      ) : (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-center gap-2">
            <p className="font-medium text-fg">
              {mode === "more" ? "Fetch more Gmail history" : "Import your Gmail history"}
            </p>
            <InfoHint label="What this does">{explanation}</InfoHint>
          </div>
          {actions}
        </div>
      )}

      {phase !== "idle" ? (
        <div data-testid="gmail-import-progress" className="mt-4 space-y-3">
          <ProgressRow
            testId="gmail-import-load"
            label="Load"
            active={phase === "loading"}
            value={
              mode === "more"
                ? pct(newLoaded, newTarget || 1)
                : pct(counts.total, target || counts.total)
            }
            detail={
              mode === "more"
                ? `${newLoaded} / ${newTarget} new`
                : `${counts.total} / ${target || counts.total} loaded`
            }
          />
          <ProgressRow
            testId="gmail-import-triage"
            label="Triage"
            active={phase === "triaging"}
            value={pct(checked, counts.total)}
            detail={`${checked} / ${counts.total} checked · ${counts.relevant + counts.analyzed} relevant`}
          />
          <ProgressRow
            testId="gmail-import-analyze"
            label="Analyze"
            active={phase === "analyzing"}
            value={relevantEver > 0 ? pct(counts.analyzed, relevantEver) : 100}
            detail={`${counts.analyzed} / ${relevantEver} analyzed`}
          />
        </div>
      ) : null}

      {busy ? (
        <p className="mt-3 text-xs text-accent-text">
          {phase === "loading"
            ? "Loading messages…"
            : phase === "triaging"
              ? "Checking which are recruiter messages, one at a time. On a local model the first one is slow while it loads, then it speeds up."
              : "Analyzing relevant messages closely. This is the slowest step on a local model — switch to a cloud model in Settings for a faster run."}
        </p>
      ) : null}

      {phase === "done" ? (
        <p data-testid="gmail-import-done" className="mt-3 text-sm font-medium text-good">
          {mode === "more"
            ? `Fetched ${newLoaded} more older email${newLoaded === 1 ? "" : "s"}. `
            : `Imported ${counts.total}. `}
          {counts.analyzed} relevant analyzed, {counts.notRelevant} skipped as not
          relevant (running total).
        </p>
      ) : null}

      {phase === "error" ? (
        <p data-testid="gmail-import-error" className="mt-3 text-sm text-bad">
          {error ?? "Import failed."} You can retry.
        </p>
      ) : null}
    </div>
  );
}
