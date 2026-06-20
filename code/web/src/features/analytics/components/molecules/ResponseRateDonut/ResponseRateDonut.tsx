"use client";

import type { ResponseRateDonutProps } from "./ResponseRateDonut.types";

/**
 * FR-13 response-rate donut — CSS conic-gradient, no Recharts. Shows the
 * percentage of conversations where the recruiter replied after the user's
 * message. Shows a hint when there are no replies yet.
 */
export function ResponseRateDonut({ responseRate }: ResponseRateDonutProps) {
  const { replied, responded, percent } = responseRate;

  const angle = (percent / 100) * 360;
  const conicBg = `conic-gradient(var(--color-accent) 0deg ${angle}deg, var(--color-inset) ${angle}deg)`;

  const isEmpty = replied === 0;

  return (
    <section
      data-testid="analytics-response-rate"
      className="glass flex flex-col rounded-[18px] p-[22px]"
    >
      <div className="w-full">
        <h2 className="text-base font-bold tracking-[-0.2px] text-fg">Response rate</h2>
        <p className="mt-1 text-[13px] text-muted">Recruiters who replied after your message</p>
      </div>

      {isEmpty ? (
        <div className="mt-6 flex flex-1 flex-col items-center justify-center gap-2">
          <p
            data-testid="response-rate-no-data"
            className="text-sm text-[color:var(--color-muted)]"
          >
            No replies yet — keep sending!
          </p>
        </div>
      ) : (
        <>
          {/* Donut */}
          <div className="relative mx-auto my-[18px] flex h-[180px] w-[180px] items-center justify-center">
            {/* Conic-gradient ring */}
            <div
              className="absolute inset-0 rounded-full"
              style={{ background: conicBg }}
            />
            {/* Inner hole */}
            <div
              className="absolute inset-[22px] rounded-full shadow-[inset_0_1px_3px_rgba(0,0,0,0.5)]"
              style={{ background: "var(--color-bg)" }}
            />
            {/* Center content */}
            <div className="relative z-10 flex flex-col items-center">
              <span
                data-testid="response-rate-percent"
                className="text-[34px] font-bold leading-none tracking-[-1px] text-fg"
              >
                {percent}%
              </span>
              <span className="mt-1 text-[12px] text-[color:var(--color-muted)]">replied</span>
            </div>
          </div>

          {/* Legend */}
          <div className="flex items-center gap-4 self-center">
            <div className="flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ background: "var(--color-accent)" }}
              />
              <span className="text-[12px] text-[color:var(--color-muted)]">
                Replied ({responded})
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-full border border-[color:var(--color-line)]"
                style={{ background: "var(--color-inset)" }}
              />
              <span className="text-[12px] text-[color:var(--color-muted)]">
                Awaiting ({replied - responded})
              </span>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
