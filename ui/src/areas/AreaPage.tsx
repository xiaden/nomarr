import type { ReactNode } from "react";

import { area as areaCopy, type AreaKey } from "@/copy/areas";
import { cn } from "@/lib/cn";

/**
 * Standard area heading: name, one-line purpose (both from copy/areas.ts), then content.
 * `wide` is for data views (about 1,280 px instead of 1,024 px).
 */
export function AreaPage({
  area,
  title,
  blurb,
  wide,
  children,
}: {
  area: AreaKey;
  /** Overrides, for states like the first-run welcome. */
  title?: string;
  blurb?: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const copy = areaCopy(area);
  return (
    <div className={cn("motion-page mx-auto flex w-full flex-col gap-5", wide ? "max-w-7xl" : "max-w-5xl")}>
      <header>
        <h1 className="text-2xl font-semibold">{title ?? copy.label}</h1>
        <p className="mt-1 text-muted">{blurb ?? copy.blurb}</p>
      </header>
      {children}
    </div>
  );
}
