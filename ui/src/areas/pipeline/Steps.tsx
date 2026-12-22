import { Check, ChevronDown, Circle, Loader2, Minus } from "lucide-react";

import { cn } from "@/lib/cn";
import { STAGES, type StageKey, type StepState } from "@/lib/stage";

const ICONS: Record<StepState, typeof Check> = { done: Check, active: Loader2, waiting: Circle, skipped: Minus };

/** What each step says about itself, under its name. `next` is the first waiting step when nothing is running. */
function stateLabel(state: StepState, isNext: boolean): string {
  if (state === "done") return "Done";
  if (state === "active") return "Working";
  if (state === "skipped") return "Off";
  return isNext ? "Next" : "Waiting";
}

/**
 * The four pipeline steps: done, working, next or waiting, each said in words as well as shown.
 * A step is a button (chevron, hover, pressed state) that opens its explanation.
 * Local to Pipeline: the shared StageSteps has no wording for the state and no clickable look.
 */
export function Steps({
  steps,
  selected,
  onSelect,
}: {
  steps: Record<StageKey, StepState>;
  selected?: StageKey;
  onSelect: (key: StageKey) => void;
}) {
  const running = STAGES.some(({ key }) => steps[key] === "active");
  const nextKey = running ? undefined : STAGES.find(({ key }) => steps[key] === "waiting")?.key;
  return (
    <ol className="grid grid-cols-4 gap-2">
      {STAGES.map(({ key, label }) => {
        const state = steps[key];
        const isNext = key === nextKey;
        const Icon = ICONS[state];
        return (
          <li key={key}>
            <button
              type="button"
              aria-expanded={selected === key}
              onClick={() => onSelect(key)}
              className={cn(
                "flex w-full flex-col items-center gap-1 rounded-lg border px-1 py-2 text-xs transition-colors duration-fast ease-enter hover:bg-raised",
                selected === key ? "border-transparent bg-raised" : "border-transparent",
              )}
            >
              <span
                className={cn(
                  "flex size-7 items-center justify-center rounded-full border",
                  state === "done" && "border-calm bg-calm/10 text-calm",
                  state === "active" && "border-accent text-accent",
                  isNext && "border-accent text-accent",
                  !isNext && (state === "waiting" || state === "skipped") && "border-edge text-muted",
                )}
              >
                <Icon className="size-3.5" />
              </span>
              <span className="inline-flex items-center gap-0.5 text-sm text-text">
                {label}
                <ChevronDown
                  aria-hidden
                  className={cn("size-3.5 text-muted transition-transform", selected === key && "rotate-180")}
                />
              </span>
              <span className={cn(isNext || state === "active" ? "text-accent" : "text-muted")}>
                {stateLabel(state, isNext)}
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
