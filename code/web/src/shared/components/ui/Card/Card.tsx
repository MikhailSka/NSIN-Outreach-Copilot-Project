import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  title?: string;
  /**
   * Optional UI-kit `.soft-head` icon tile shown before the title — a 30px
   * rounded violet-glass square (pass an 18px-ish SVG/glyph). Ignored without a title.
   */
  icon?: ReactNode;
  children: ReactNode;
}

/**
 * The base surface (UI-kit geometry): an 18px frosted-glass card (the `.glass`
 * recipe — translucent fill, violet-tinted hairline border, soft depth + blur). With
 * a title it gets a `.soft-head` band — an optional small rounded icon tile + the
 * title — over a hairline divider, then the padded body — matching the kit's
 * card / soft-card construction.
 */
export function Card({ title, icon, className = "", children, ...props }: CardProps) {
  return (
    <section
      className={`glass overflow-hidden rounded-[18px] ${className}`.trim()}
      {...props}
    >
      {title ? (
        <div className="flex items-center gap-2.5 border-b border-line px-5 py-4">
          {icon ? (
            <span
              aria-hidden="true"
              className="grid h-[30px] w-[30px] shrink-0 place-items-center rounded-[9px] border border-line bg-accent-soft text-accent"
            >
              {icon}
            </span>
          ) : null}
          <h2 className="text-[15px] font-bold tracking-[-0.1px] text-fg">{title}</h2>
        </div>
      ) : null}
      <div className="p-5">{children}</div>
    </section>
  );
}
