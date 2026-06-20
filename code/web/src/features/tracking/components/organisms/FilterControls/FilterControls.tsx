"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { Checkbox } from "@/shared/components/ui/Checkbox";
import { Select, type SelectOption } from "@/shared/components/ui/Select";

import { SearchField } from "../../molecules/SearchField";
import { directionLabels, goalFitLabels, stageLabels } from "../../../lib/labels";
import type {
  Channel,
  ConversationStage,
  Direction,
  GoalFit,
} from "../../../types/tracking.types";

const stageOptions: SelectOption[] = (
  Object.keys(stageLabels) as ConversationStage[]
).map((value) => ({ value, label: stageLabels[value] }));

const directionOptions: SelectOption[] = (
  Object.keys(directionLabels) as Direction[]
).map((value) => ({ value, label: directionLabels[value] }));

const goalFitOptions: SelectOption[] = (
  Object.keys(goalFitLabels) as GoalFit[]
).map((value) => ({ value, label: goalFitLabels[value] }));

const channelOptions: SelectOption[] = [
  { value: "email", label: "Email" },
  { value: "linkedin", label: "LinkedIn" },
  { value: "other", label: "Other" },
] satisfies { value: Channel; label: string }[];

/** Panel filter keys (everything except the always-visible `company` search). */
const FILTER_KEYS = ["stage", "channel", "direction", "goal_fit", "needs_response"] as const;

interface FilterControlsProps {
  /** The status tabs (server-rendered) shown on the left of the control row. */
  tabs: ReactNode;
  /** Route the filters rewrite. Defaults to `/conversations`. */
  basePath?: string;
}

/**
 * FR-12 conversation controls. A single row holds the status tabs, a debounced
 * company search, and a Filters toggle; the Stage/Channel/Direction/Goal-fit
 * controls + "Needs a response" live in a collapsible panel so they don't crowd
 * the list. Every change rewrites the URL query (the list is server-rendered from
 * `searchParams`); changing any filter resets pagination to page 1.
 */
export function FilterControls({ tabs, basePath = "/conversations" }: FilterControlsProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const pathname = usePathname() ?? basePath;
  const [open, setOpen] = useState(false);

  const get = (key: string) => searchParams.get(key) ?? "";
  const activeCount = FILTER_KEYS.filter((key) => searchParams.get(key)).length;

  function buildQuery(mutate: (params: URLSearchParams) => void): string {
    const params = new URLSearchParams(searchParams.toString());
    mutate(params);
    params.delete("page"); // any filter change returns to the first page
    const qs = params.toString();
    return qs.length > 0 ? `${pathname}?${qs}` : pathname;
  }

  /** Discrete filter changes push a history entry. */
  function setOrDelete(key: string, value: string): void {
    router.push(
      buildQuery((params) => {
        if (value) params.set(key, value);
        else params.delete(key);
      }),
    );
  }

  /** The debounced search replaces (rather than pushes) so typing doesn't fill history. */
  function setCompany(value: string): void {
    router.replace(
      buildQuery((params) => {
        if (value) params.set("company", value);
        else params.delete("company");
      }),
    );
  }

  function clearAll(): void {
    router.push(buildQuery((params) => FILTER_KEYS.forEach((key) => params.delete(key))));
  }

  return (
    <div data-testid="conversation-filters" className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        {tabs}
        <div className="ml-auto flex flex-wrap items-center gap-2.5">
          <SearchField
            initialValue={get("company")}
            onDebouncedChange={setCompany}
            data-testid="filter-company"
            aria-label="Search by company"
          />
          <button
            type="button"
            data-testid="filters-toggle"
            aria-expanded={open}
            onClick={() => setOpen((current) => !current)}
            className={`inline-flex shrink-0 items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg ${
              open || activeCount > 0
                ? "border-[color:var(--color-accent-soft-2)] bg-accent-soft text-accent-text"
                : "border-line-strong bg-glass text-fg-soft hover:bg-surface-2 hover:text-accent-text"
            }`}
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
              className="h-4 w-4"
            >
              <path d="M3 5h18M6 12h12M10 19h4" />
            </svg>
            Filters
            {activeCount > 0 ? (
              <span className="inline-flex h-5 min-w-[20px] items-center justify-center rounded-full bg-[#7c5cff] px-1.5 text-[11px] font-bold text-white">
                {activeCount}
              </span>
            ) : null}
          </button>
        </div>
      </div>

      {open ? (
        <div data-testid="filter-panel" className="glass space-y-4 rounded-[18px] p-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <FilterCell label="Stage">
              <Select
                value={get("stage")}
                onChange={(value) => setOrDelete("stage", value)}
                options={stageOptions}
                placeholder="All stages"
                aria-label="Filter by stage"
                data-testid="filter-stage"
              />
            </FilterCell>
            <FilterCell label="Channel">
              <Select
                value={get("channel")}
                onChange={(value) => setOrDelete("channel", value)}
                options={channelOptions}
                placeholder="All channels"
                aria-label="Filter by channel"
                data-testid="filter-channel"
              />
            </FilterCell>
            <FilterCell label="Direction">
              <Select
                value={get("direction")}
                onChange={(value) => setOrDelete("direction", value)}
                options={directionOptions}
                placeholder="All directions"
                aria-label="Filter by direction"
                data-testid="filter-direction"
              />
            </FilterCell>
            <FilterCell label="Goal fit">
              <Select
                value={get("goal_fit")}
                onChange={(value) => setOrDelete("goal_fit", value)}
                options={goalFitOptions}
                placeholder="Any fit"
                aria-label="Filter by goal fit"
                data-testid="filter-goal-fit"
              />
            </FilterCell>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Checkbox
              checked={get("needs_response") === "true"}
              onChange={(event) =>
                setOrDelete("needs_response", event.target.checked ? "true" : "")
              }
              data-testid="filter-needs-response"
              label="Needs a response"
            />
            {activeCount > 0 ? (
              <button
                type="button"
                data-testid="filters-clear"
                onClick={clearAll}
                className="text-sm font-medium text-muted transition-colors hover:text-accent-text"
              >
                Clear filters
              </button>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function FilterCell({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <span className="block text-xs font-medium text-muted">{label}</span>
      {children}
    </div>
  );
}
