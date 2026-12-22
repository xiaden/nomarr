import type { CSSProperties } from "react";

import { formatCount } from "@/lib/format";

/** Horizontal bars with labels: the clearest form for "count per category". */
export function BarList({ items, max }: { items: { label: string; value: number }[]; max?: number }) {
  const top = max ?? Math.max(1, ...items.map((item) => item.value));
  return (
    <ul className="flex flex-col gap-1.5">
      {items.map((item, index) => (
        <li key={item.label} className="grid grid-cols-[minmax(6rem,10rem)_1fr_3rem] items-center gap-3 text-sm">
          <span className="truncate text-muted">{item.label}</span>
          <span className="h-2.5 rounded-full bg-raised">
            <span
              className="motion-bar block h-full rounded-full bg-accent/80"
              style={{ width: `${(item.value / top) * 100}%`, "--i": index } as CSSProperties}
            />
          </span>
          <span className="text-right tabular-nums text-muted">{formatCount(item.value)}</span>
        </li>
      ))}
    </ul>
  );
}
