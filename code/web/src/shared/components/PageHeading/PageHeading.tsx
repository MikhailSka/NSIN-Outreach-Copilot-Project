interface PageHeadingProps {
  title: string;
  description?: string;
}

/** A consistent page title + optional description block for route screens. */
export function PageHeading({ title, description }: PageHeadingProps) {
  return (
    <div className="mb-6">
      <h1 className="text-[27px] font-bold leading-tight tracking-[-0.5px] text-fg">
        {title}
      </h1>
      {description ? (
        <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-muted">
          {description}
        </p>
      ) : null}
    </div>
  );
}
