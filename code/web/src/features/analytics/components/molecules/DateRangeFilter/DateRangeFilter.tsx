"use client";

import { useRouter, useSearchParams } from "next/navigation";

import { Button } from "@/shared/components/ui/Button";
import { Input } from "@/shared/components/ui/Input";

const inputClass = "w-44";

/**
 * FR-13 date-range filter. Each change rewrites the `/analytics` URL query (the
 * dashboard is server-rendered from `searchParams`). "Clear" drops both dates.
 */
export function DateRangeFilter() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const dateFrom = searchParams.get("date_from") ?? "";
  const dateTo = searchParams.get("date_to") ?? "";

  /** Set or delete a query key and navigate, preserving the other date. */
  function setOrDelete(key: "date_from" | "date_to", value: string): void {
    const params = new URLSearchParams(searchParams.toString());
    if (value) params.set(key, value);
    else params.delete(key);
    const qs = params.toString();
    router.push(qs.length > 0 ? `/analytics?${qs}` : "/analytics");
  }

  function clear(): void {
    router.push("/analytics");
  }

  return (
    <div
      data-testid="analytics-date-filter"
      className="glass flex flex-wrap items-end gap-3 rounded-[18px] p-4"
    >
      <label className="space-y-1 text-xs font-medium text-fg-soft">
        From
        <Input
          data-testid="analytics-date-from"
          type="date"
          aria-label="Filter from date"
          className={inputClass}
          value={dateFrom}
          onChange={(e) => setOrDelete("date_from", e.target.value)}
        />
      </label>

      <label className="space-y-1 text-xs font-medium text-fg-soft">
        To
        <Input
          data-testid="analytics-date-to"
          type="date"
          aria-label="Filter to date"
          className={inputClass}
          value={dateTo}
          onChange={(e) => setOrDelete("date_to", e.target.value)}
        />
      </label>

      <Button
        type="button"
        variant="secondary"
        data-testid="analytics-date-clear"
        onClick={clear}
      >
        Clear
      </Button>
    </div>
  );
}
