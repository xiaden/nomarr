import type { CSSProperties } from "react";

import { formatCount } from "@/lib/format";

import type { moodPairs } from "./moods";

/** A mood against its opposite in one bar as wide as the library; the gap between them is the songs that are neither. */
export function MoodBars({ pairs, songs }: { pairs: ReturnType<typeof moodPairs>; songs: number }) {
  const share = (count: number) => (count / Math.max(1, songs)) * 100;
  const width = (count: number, index: number) => ({ width: `${share(count)}%`, "--i": index }) as CSSProperties;
  const numbers = (count: number) => (
    <span className="tabular-nums text-muted">
      {Math.round(share(count))}% · {formatCount(count)}
    </span>
  );
  return (
    <ul className="flex flex-col gap-3">
      {pairs.map(({ left, mood }, index) => (
        <li key={mood.mood} className="text-sm">
          <span className="mb-1 flex justify-between gap-3">
            {left && (
              <span className="flex flex-col sm:flex-row sm:gap-1.5">
                <span>{left.mood}</span> {numbers(left.songs)}
              </span>
            )}
            <span className="ml-auto flex flex-col items-end sm:flex-row-reverse sm:gap-1.5">
              <span>{mood.mood}</span> {numbers(mood.songs)}
            </span>
          </span>
          <span className="flex h-2.5 overflow-hidden rounded-full bg-raised">
            {left && <span className="block h-full bg-muted/60" style={width(left.songs, index)} />}
            <span className="ml-auto block h-full bg-accent/80" style={width(mood.songs, index)} />
          </span>
        </li>
      ))}
    </ul>
  );
}
