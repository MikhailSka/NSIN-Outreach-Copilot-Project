"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import {
  listAvailableModels,
  type ModelOverride,
  type ModelProviderGroup,
} from "@/shared/api/models.actions";

// Re-exported so existing `@/shared/components/ui/ModelRunMenu` importers are unchanged;
// the type itself is defined once in the model API module (`models.actions`).
export type { ModelOverride };

interface ModelRunMenuProps {
  /** Main button label (e.g. "Re-analyze", "Regenerate", "Re-research"). */
  label: string;
  /** Run the action: `null` = the configured default model, else the chosen override. */
  onRun: (override: ModelOverride | null) => void | Promise<void>;
  /** Disable the whole control while the action is running. */
  pending?: boolean;
  /** Visual weight of the primary button. */
  variant?: "primary" | "secondary";
  /** Optional leading icon for the main button. */
  icon?: ReactNode;
  className?: string;
  "data-testid"?: string;
}

/** Friendly provider headers in the dropdown (ids → human labels). */
const PROVIDER_LABEL: Record<string, string> = {
  ollama: "Local · Ollama",
  gemini: "Google · Gemini",
};

function providerLabel(provider: string): string {
  return PROVIDER_LABEL[provider] ?? provider;
}

/**
 * A split "run this action" control (FR-14): the main button runs with the configured
 * default model, and the attached ▾ opens a searchable dropdown of every model from
 * the connected providers (local Ollama + key-connected Gemini) so the user can run
 * this one pass with a SPECIFIC model. Used on reanalyze / regenerate / re-research.
 *
 * The menu is portaled to `document.body` with fixed positioning so it always floats
 * above the frosted-glass cards (which would otherwise trap it in their own stacking
 * context), and closes on outside-click / Escape / scroll-outside — the same pattern as
 * the shared `Select`.
 */
export function ModelRunMenu({
  label,
  onRun,
  pending = false,
  variant = "secondary",
  icon,
  className,
  "data-testid": testId,
}: ModelRunMenuProps) {
  const [open, setOpen] = useState(false);
  const [groups, setGroups] = useState<ModelProviderGroup[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [rect, setRect] = useState<{ top: number; right: number } | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setGroups(await listAvailableModels());
    setLoading(false);
  }, []);

  function openMenu() {
    const r = rootRef.current?.getBoundingClientRect();
    if (r) setRect({ top: r.bottom + 6, right: Math.max(8, window.innerWidth - r.right) });
    if (groups === null && !loading) void load();
    setQuery("");
    setOpen(true);
  }

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      const target = event.target as Node;
      if (rootRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    function onScroll(event: Event) {
      // Ignore scrolling INSIDE the menu's own list; close on any outer scroll.
      if (menuRef.current?.contains(event.target as Node)) return;
      setOpen(false);
    }
    function onResize() {
      setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onResize);
    };
  }, [open]);

  async function choose(override: ModelOverride | null) {
    setOpen(false);
    await onRun(override);
  }

  const isPrimary = variant === "primary";
  const shell = isPrimary
    ? "accent-grad text-white shadow-[var(--shadow-accent)]"
    : "border border-line-strong bg-glass text-fg-soft";
  const hover = isPrimary ? "hover:bg-white/10" : "hover:bg-surface-2 hover:text-accent-text";
  const divider = isPrimary ? "border-white/25" : "border-line-strong";

  const needle = query.trim().toLowerCase();
  const usable = (groups ?? [])
    .filter((g) => g.ok && g.models.length > 0)
    .map((g) => ({
      ...g,
      models: needle ? g.models.filter((m) => m.toLowerCase().includes(needle)) : g.models,
    }))
    .filter((g) => g.models.length > 0);
  const noProviders = groups !== null && !loading && usable.length === 0 && needle === "";

  return (
    <div
      ref={rootRef}
      data-testid={testId}
      className={`inline-flex items-stretch overflow-hidden rounded-full text-sm font-semibold transition-[filter,box-shadow] disabled:opacity-70 ${shell} ${className ?? ""}`}
    >
      <button
        type="button"
        data-testid={testId ? `${testId}-run` : undefined}
        disabled={pending}
        onClick={() => void onRun(null)}
        className={`inline-flex items-center gap-2 whitespace-nowrap px-[18px] py-2.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg disabled:cursor-not-allowed ${hover}`}
      >
        {icon}
        {label}
      </button>
      <button
        type="button"
        data-testid={testId ? `${testId}-trigger` : "model-menu-trigger"}
        disabled={pending}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Run with a specific model"
        onClick={() => (open ? setOpen(false) : openMenu())}
        className={`inline-flex items-center border-l px-2.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:cursor-not-allowed ${divider} ${hover}`}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" className="h-3.5 w-3.5">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>

      {open && rect
        ? createPortal(
            <div
              ref={menuRef}
              role="menu"
              data-testid="model-menu"
              style={{ position: "fixed", top: rect.top, right: rect.right, zIndex: 70 }}
              className="w-72 overflow-hidden rounded-[14px] border border-line-strong bg-surface-2 shadow-pop"
            >
              <div className="border-b border-line p-2">
                <input
                  type="text"
                  autoFocus
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search models…"
                  data-testid="model-menu-search"
                  className="w-full rounded-[10px] border border-line bg-inset px-3 py-2 text-[13px] text-fg placeholder:text-muted-soft focus:border-accent-soft-2 focus:outline-none"
                />
              </div>
              <div className="max-h-72 overflow-auto p-1.5">
                <button
                  type="button"
                  role="menuitem"
                  data-testid="model-menu-default"
                  onClick={() => void choose(null)}
                  className="flex w-full items-center gap-2 rounded-[9px] px-3 py-2 text-left text-[13px] font-semibold text-fg-soft transition-colors hover:bg-accent-soft hover:text-fg"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-[14px] w-[14px] shrink-0 text-accent-text">
                    <path d="M12 2l1.9 5.1L19 9l-5.1 1.9L12 16l-1.9-5.1L5 9l5.1-1.9z" />
                  </svg>
                  Default model
                </button>

                {loading ? (
                  <p className="px-3 py-3 text-[13px] text-muted">Loading models…</p>
                ) : null}

                {usable.map((group) => (
                  <div key={group.provider} className="mt-1">
                    <p className="px-3 pb-1 pt-2 text-[10.5px] font-bold uppercase tracking-[0.4px] text-muted-soft">
                      {providerLabel(group.provider)}
                    </p>
                    {group.models.map((model) => (
                      <button
                        key={`${group.provider}:${model}`}
                        type="button"
                        role="menuitem"
                        data-testid="model-menu-option"
                        onClick={() => void choose({ provider: group.provider, model })}
                        className="flex w-full items-center rounded-[9px] px-3 py-1.5 text-left text-[13px] text-fg-soft transition-colors hover:bg-accent-soft hover:text-fg"
                      >
                        <span className="truncate">{model}</span>
                      </button>
                    ))}
                  </div>
                ))}

                {noProviders ? (
                  <p className="px-3 py-3 text-[12.5px] text-muted">
                    No extra models found. Connect Ollama or a Gemini key in Settings to
                    pick a specific model.
                  </p>
                ) : null}
                {!loading && needle && usable.length === 0 ? (
                  <p className="px-3 py-3 text-[12.5px] text-muted">No models match “{query}”.</p>
                ) : null}
              </div>
            </div>,
            document.body,
          )
        : null}
    </div>
  );
}
