import { formatCount } from "@/lib/format";

export interface LegendEntry {
  code: number;
  name: string;
  count: number;
  colour: string;
}

/** What the dots' colours mean. Picking one makes its dots stand out and fades the others; picking it again undoes it. */
export function MapLegend({
  label,
  entries,
  picked,
  onPick,
}: {
  label: string;
  entries: readonly LegendEntry[];
  picked: number | null;
  onPick: (code: number | null) => void;
}) {
  return (
    // One row to swipe on a phone, so what was picked stays right under the map.
    <ul className="flex gap-1.5 max-sm:overflow-x-auto max-sm:pb-1 sm:flex-wrap" aria-label={label}>
      {entries.map(({ code, name, count, colour }) => (
        <li key={name} className="shrink-0">
          <button
            type="button"
            aria-pressed={picked === code}
            onClick={() => onPick(picked === code ? null : code)}
            className="inline-flex min-h-7 items-center gap-1.5 rounded-full bg-raised px-2.5 text-xs text-muted transition-colors duration-fast hover:text-text aria-pressed:text-text aria-pressed:outline aria-pressed:outline-1 aria-pressed:outline-edge pointer-coarse:min-h-11"
          >
            <span className="size-2.5 rounded-full" style={{ background: colour }} />
            {name} · {formatCount(count)}
          </button>
        </li>
      ))}
    </ul>
  );
}
