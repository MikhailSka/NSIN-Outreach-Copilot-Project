"use client";

import { ProgressBar } from "@/shared/components/ui/ProgressBar";

import type { OllamaPullProgressProps } from "./OllamaPullProgress.types";

const UNITS = ["B", "KB", "MB", "GB"] as const;

/**
 * Format a byte count as a human-readable size (B/KB/MB/GB), e.g. 1536 → "1.5 KB".
 * Caps at GB — model layers don't exceed that order for this app's use.
 */
function formatBytes(bytes: number): string {
  if (bytes <= 0) return "0 B";
  const exponent = Math.min(
    UNITS.length - 1,
    Math.floor(Math.log(bytes) / Math.log(1024)),
  );
  const value = bytes / 1024 ** exponent;
  // Whole numbers for bytes; one decimal for KB and up.
  const formatted = exponent === 0 ? String(value) : value.toFixed(1);
  return `${formatted} ${UNITS[exponent]}`;
}

/**
 * Live download progress for a background Ollama pull (SET-2). Shows which model
 * is downloading, Ollama's latest status line, the byte progress + percentage
 * (when a sized layer is known), and a {@link ProgressBar} — determinate once
 * `total > 0`, otherwise an indeterminate shimmer while the pull spins up.
 */
export function OllamaPullProgress({ model, progress }: OllamaPullProgressProps) {
  const total = progress?.total ?? 0;
  const completed = progress?.completed ?? 0;
  const pct = total > 0 ? Math.round((completed / total) * 100) : null;

  return (
    <div
      data-testid="ollama-pull-progress"
      className="glass space-y-2.5 rounded-[14px] p-4"
    >
      <p className="text-xs text-fg-soft">
        Downloading <span className="font-medium text-fg">{model}</span>
        {progress?.status ? <span className="text-muted"> — {progress.status}</span> : null}
      </p>

      {total > 0 ? (
        <p className="text-xs font-medium text-fg-soft">
          {formatBytes(completed)} / {formatBytes(total)} ({pct}%)
        </p>
      ) : null}

      <ProgressBar value={pct} label={`Downloading ${model}`} />
    </div>
  );
}
