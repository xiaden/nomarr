import type { ReactNode } from "react";

/** Standard area heading: name, one-line purpose, then content. */
export function AreaPage({ title, blurb, children }: { title: string; blurb: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="mt-1 text-muted">{blurb}</p>
      </header>
      {children}
    </div>
  );
}
