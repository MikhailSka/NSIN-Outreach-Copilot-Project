import type { StatCardProps } from "./StatCard.types";

/**
 * A labeled metric tile (FR-13), matching the dashboard StatsStrip recipe: an
 * 18px glass card with an optional 46px `rounded-[13px]` violet-glass icon tile,
 * a 13px muted label, a ~36px / 700 number with tight tracking, and an optional
 * caption beneath. Used for Total conversations and Actions counted.
 */
export function StatCard({
  label,
  value,
  caption,
  icon,
  "data-testid": testId = "stat-card",
}: StatCardProps) {
  return (
    <div
      data-testid={testId}
      className="glass glass-hover relative overflow-hidden rounded-[18px] p-5 transition-[background-color,box-shadow,transform,border-color] duration-150 hover:-translate-y-[3px]"
    >
      {icon ? (
        <div className="flex items-center justify-between">
          <span className="flex h-[46px] w-[46px] items-center justify-center rounded-[13px] border border-line bg-accent-soft text-accent [&_svg]:h-[23px] [&_svg]:w-[23px]">
            {icon}
          </span>
        </div>
      ) : null}
      <p className={`text-[13px] font-medium text-muted${icon ? " mt-4" : ""}`}>{label}</p>
      <p className="mt-0.5 text-[36px] font-bold leading-[1.05] tracking-[-1.2px] text-fg">
        {value}
      </p>
      {caption ? (
        <p data-testid="stat-card-caption" className="mt-1.5 text-[12.5px] text-muted">
          {caption}
        </p>
      ) : null}
    </div>
  );
}
