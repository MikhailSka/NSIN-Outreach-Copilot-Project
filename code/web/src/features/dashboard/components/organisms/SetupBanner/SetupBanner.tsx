import Link from "next/link";

export interface SetupBannerProps {
  title: string;
  description: string;
  ctaHref: string;
  ctaLabel: string;
  /** Distinguishes multiple banners on the dashboard (defaults to "setup-banner"). */
  testId?: string;
}

/**
 * An amber "finish setting up" prompt shown at the top of the dashboard for each
 * incomplete setup step (profile, AI model, Gmail). Fully props-driven; the route
 * decides which to render from {@link pendingSetupTasks}.
 */
export function SetupBanner({
  title,
  description,
  ctaHref,
  ctaLabel,
  testId = "setup-banner",
}: SetupBannerProps) {
  return (
    <div
      data-testid={testId}
      className="glass flex flex-col gap-3 rounded-[18px] border-warn-soft px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-warn-soft text-warn"
        >
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 9v4M12 17h.01" />
            <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
          </svg>
        </span>
        <div>
          <p className="font-medium text-fg">{title}</p>
          <p className="text-sm text-fg-soft">{description}</p>
        </div>
      </div>
      <Link
        href={ctaHref}
        data-testid={`${testId}-cta`}
        className="inline-flex shrink-0 items-center justify-center rounded-full border border-[rgba(251,191,36,0.32)] bg-warn-soft px-4 py-2 text-sm font-medium text-warn transition-colors hover:bg-[rgba(251,191,36,0.22)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-warn focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
      >
        {ctaLabel}
      </Link>
    </div>
  );
}
