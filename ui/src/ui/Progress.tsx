import { Check, Circle, Loader2, Minus } from "lucide-react";

import { cn } from "@/lib/cn";
import { STAGES, type StageKey, type StepState } from "@/lib/stage";

/** A bar of done/total. With `unknown`, the total isn't known yet and the bar pulses instead. */
export function ProgressBar({ done, total, unknown }: { done: number; total: number; unknown?: boolean }) {
  if (unknown) {
    return (
      <div className="h-2 w-full overflow-hidden rounded-full bg-raised" role="progressbar" aria-busy="true">
        <div className="h-full w-full animate-pulse rounded-full bg-accent/40 motion-reduce:animate-none" />
      </div>
    );
  }
  const percent = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-raised" role="progressbar" aria-valuenow={percent}>
      <div className="h-full rounded-full bg-accent transition-[width] duration-700" style={{ width: `${percent}%` }} />
    </div>
  );
}

const ICONS: Record<StepState, typeof Check> = { done: Check, active: Loader2, waiting: Circle, skipped: Minus };

/** The four pipeline steps with their state. Clicking a step selects it (for its explanation). */
export function StageSteps({
  steps,
  selected,
  onSelect,
}: {
  steps: Record<StageKey, StepState>;
  selected?: StageKey;
  onSelect?: (key: StageKey) => void;
}) {
  return (
    <ol className="grid grid-cols-4 gap-2">
      {STAGES.map(({ key, label }) => {
        const state = steps[key];
        const Icon = ICONS[state];
        return (
          <li key={key}>
            <button
              type="button"
              onClick={() => onSelect?.(key)}
              className={cn(
                "flex w-full flex-col items-center gap-1.5 rounded-lg px-1 py-2 text-xs transition-colors",
                onSelect && "hover:bg-raised",
                selected === key && "bg-raised",
              )}
            >
              <span
                className={cn(
                  "flex size-7 items-center justify-center rounded-full border",
                  state === "done" && "border-calm bg-calm/15 text-calm",
                  state === "active" && "border-accent text-accent",
                  state === "waiting" && "border-line text-faint",
                  state === "skipped" && "border-line text-faint",
                )}
              >
                <Icon className={cn("size-3.5", state === "active" && "animate-spin")} />
              </span>
              <span className={cn(state === "waiting" || state === "skipped" ? "text-faint" : "text-text")}>
                {label}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
