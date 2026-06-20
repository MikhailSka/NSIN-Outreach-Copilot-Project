"use client";

import { useEffect, useState } from "react";

import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";
import { Spinner } from "@/shared/components/ui/Spinner";

import { searchOllamaCatalog } from "../../../api/settings.actions";
import type { OllamaCatalogModel } from "../../../types/settings.types";

import type { OllamaModelDownloadProps } from "./OllamaModelDownload.types";

/**
 * Unified Ollama model download (FR-16). A single field does both jobs: it
 * searches the curated library (debounced) and renders each match with a button
 * per size, AND accepts an exact tag — the Download button pulls whatever the
 * user typed, verbatim. The parent owns the in-flight flag and the result so the
 * model list can refresh once a pull succeeds; this is a discovery aid plus a
 * free-text escape hatch in one panel. Replaces the former split between the
 * collapsible catalog browser and the standalone tag input.
 */
export function OllamaModelDownload({
  onPull,
  pulling,
  result,
  disabled = false,
}: OllamaModelDownloadProps) {
  const [query, setQuery] = useState("");
  const [models, setModels] = useState<OllamaCatalogModel[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const busy = pulling || disabled;
  const trimmed = query.trim();
  const canPull = trimmed.length > 0 && !busy;

  // Query the catalog (debounced) as the search term changes; a blank query lists
  // the whole catalog. The cleanup cancels a pending lookup so a fast typist never
  // races stale results in.
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const handle = setTimeout(() => {
      void (async () => {
        const result = await searchOllamaCatalog(query);
        if (cancelled) return;
        if (result.ok) {
          setModels(result.models);
          setError(null);
        } else {
          setModels([]);
          setError(result.error);
        }
        setLoading(false);
      })();
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(handle);
    };
  }, [query]);

  return (
    <div
      data-testid="ollama-download"
      className="glass space-y-2.5 rounded-[14px] p-4"
    >
      <p className="text-xs font-medium text-fg-soft">Download a model</p>

      <div className="flex flex-wrap items-center gap-2">
        <Input
          data-testid="ollama-download-input"
          value={query}
          disabled={busy}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search the library, or type a tag (e.g. qwen2.5:1.5b)"
          className="max-w-xs"
        />
        <Button
          type="button"
          variant="secondary"
          data-testid="ollama-download-submit"
          onClick={() => onPull(trimmed)}
          disabled={!canPull}
          className="px-2.5 py-1 text-xs"
        >
          {pulling ? <Spinner className="h-4 w-4" /> : null}
          {pulling ? "Downloading…" : "Download"}
        </Button>
      </div>

      {loading ? (
        <p className="inline-flex items-center gap-1.5 text-xs text-muted">
          <Spinner className="h-3.5 w-3.5" />
          Searching…
        </p>
      ) : error ? (
        <p data-testid="ollama-download-error" className="text-xs text-bad">
          {error}
        </p>
      ) : models.length === 0 ? (
        <p data-testid="ollama-download-empty" className="text-xs text-muted">
          No library models match{trimmed ? ` "${trimmed}"` : ""}. You can still
          download an exact tag above.
        </p>
      ) : (
        <ul className="max-h-56 space-y-2 overflow-y-auto pr-1">
          {models.map((model) => (
            <li
              key={model.name}
              className="glass rounded-[14px] p-3"
            >
              <p className="text-sm font-medium text-fg">{model.name}</p>
              <p className="text-xs text-muted">{model.description}</p>
              <div
                data-testid={`download-${model.name}`}
                className="mt-2 flex flex-wrap gap-1.5"
              >
                {model.sizes.length > 0 ? (
                  model.sizes.map((size) => (
                    <Button
                      key={size}
                      type="button"
                      variant="secondary"
                      onClick={() => onPull(`${model.name}:${size}`)}
                      disabled={busy}
                      className="px-2.5 py-1 text-xs"
                    >
                      {size}
                    </Button>
                  ))
                ) : (
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => onPull(model.name)}
                    disabled={busy}
                    className="px-2.5 py-1 text-xs"
                  >
                    Download
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {!pulling && result ? (
        <p
          data-testid="ollama-download-result"
          className={
            result.ok ? "text-xs font-medium text-good" : "text-xs text-bad"
          }
        >
          {result.ok
            ? `✓ Downloaded ${result.model}. Refresh the model list to select it.`
            : `✗ ${result.error ?? "Download failed."}`}
        </p>
      ) : null}
    </div>
  );
}
