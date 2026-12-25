import { Check, ChevronDown, Loader2, Minus } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

import { PIPELINE_CARD_HINT, PIPELINE_CARD_TITLE, STEP_LABELS, writeLabel } from "@/copy/pipeline";
import { cn } from "@/lib/cn";
import { useLibraryActions, type Library } from "@/lib/libraries";
import type { PipelineStep, StepAction, StepKey } from "@/lib/pipelineSteps";
import { describeLibrary } from "@/lib/stage";
import { useStatus } from "@/lib/status";
import { useTextSearchWork } from "@/lib/textSearch";
import { useWriteNow } from "@/lib/writeNow";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ProgressBar } from "@/ui/Progress";
import { Status } from "@/ui/Status";

import { StepPanel } from "./StepPanels";

/** The circle before a step's name: a check, a spinner, its number, or a warning mark. */
function StepMark({ step, index }: { step: PipelineStep; index: number }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-8 shrink-0 items-center justify-center rounded-full border text-sm",
        step.state === "done" && "border-calm bg-calm/10 text-calm",
        step.state === "active" && "border-accent text-accent",
        step.state === "warn" && "border-alert bg-alert/10 font-semibold text-alert",
        (step.state === "waiting" || step.state === "off") && "border-edge text-muted",
      )}
    >
      {step.state === "done" ? (
        <Check className="size-4" />
      ) : step.state === "active" ? (
        <Loader2 className="size-4 animate-spin motion-reduce:animate-none" />
      ) : step.state === "warn" ? (
        "!"
      ) : step.state === "off" ? (
        <Minus className="size-4" />
      ) : (
        index + 1
      )}
    </span>
  );
}

const STATE_WORDS: Record<PipelineStep["state"], string> = {
  done: "Done.",
  active: "Working.",
  waiting: "Waiting.",
  warn: "Needs you.",
  off: "Off.",
};

/**
 * The one button a step shows beside its name, with the work it does. Shared by the step rows and by "Needs you",
 * so both press the same thing.
 */
export function useStepActions(libraries: readonly Library[]) {
  const actions = useLibraryActions();
  const snapshot = useStatus();
  const write = useWriteNow();
  const search = useTextSearchWork();
  const labels = (action: StepAction): string => {
    if (action === "scan") return "Scan now";
    if (action === "write") return writeLabel(write.files, write.edits);
    return action === "search-continue" ? "Continue" : "Try again";
  };
  function run(action: StepAction) {
    if (action === "scan") {
      // A library that was never read needs every file looked at; after that a scan only checks what changed.
      for (const library of libraries) {
        const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
        const view = describeLibrary(library, status, snapshot);
        if (view.busy) continue;
        actions.scan.mutate({ library, full: view.next === "scan" });
      }
    } else if (action === "write") void write.run();
    else search.build.mutate();
  }
  const pending = actions.scan.isPending || write.pending || search.build.isPending;
  const error = actions.scan.error ?? write.error ?? search.build.error;
  const busy = libraries.some((library) => {
    const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
    return describeLibrary(library, status, snapshot).busy;
  });
  return { labels, run, pending, error, busy };
}

export function StepButton({
  action,
  tone,
  controls,
}: {
  action: StepAction;
  tone?: "action" | "quiet";
  controls: ReturnType<typeof useStepActions>;
}) {
  return (
    <Button
      tone={tone}
      className="min-h-11 shrink-0"
      disabled={controls.pending || (action === "scan" && controls.busy)}
      onClick={() => controls.run(action)}
    >
      {controls.labels(action)}
    </Button>
  );
}

/**
 * The four steps, each opening to its explanation and controls. The open ones live in the page address
 * (`?step=write`), so "Needs you" and the text search sentence in Explore can open the right one.
 */
export function PipelineCard({ steps, libraries }: { steps: readonly PipelineStep[]; libraries: readonly Library[] }) {
  const [params, setParams] = useSearchParams();
  const wanted = params.get("step");
  const [local, setLocal] = useState<ReadonlySet<StepKey>>(new Set());
  const controls = useStepActions(libraries);
  // A step named in the address is open on top of the ones opened by hand.
  const open = new Set<StepKey>(local);
  if (wanted) open.add(wanted as StepKey);

  useEffect(() => {
    if (wanted) document.getElementById(`step-${wanted}`)?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [wanted]);

  const toggle = (key: StepKey) => {
    if (key === wanted) {
      setParams(
        (current) => {
          const copy = new URLSearchParams(current);
          copy.delete("step");
          return copy;
        },
        { replace: true, preventScrollReset: true },
      );
      setLocal((current) => {
        const next = new Set(current);
        next.delete(key);
        return next;
      });
      return;
    }
    setLocal((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  };

  return (
    <Card aria-labelledby="pipeline-title">
      <CardTitle aside={<span className="hidden text-sm text-muted sm:inline">{PIPELINE_CARD_HINT}</span>}>
        <span id="pipeline-title">{PIPELINE_CARD_TITLE}</span>
      </CardTitle>
      <p className="mb-2 text-sm text-muted sm:hidden">{PIPELINE_CARD_HINT}</p>
      <ol>
        {steps.map((step, index) => {
          const label = STEP_LABELS[step.key];
          const isOpen = open.has(step.key);
          const panelId = `panel-${step.key}`;
          return (
            <li key={step.key} id={`step-${step.key}`} className="scroll-mt-20 border-t border-line first:border-t-0">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={panelId}
                  onClick={() => toggle(step.key)}
                  className="flex min-h-11 min-w-0 flex-1 basis-56 items-center gap-3 rounded-lg text-left max-sm:basis-48"
                >
                  <StepMark step={step} index={index} />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">
                      {label}
                      <span className="sr-only"> {STATE_WORDS[step.state]}</span>
                    </span>
                    <span className={cn("block text-sm", step.state === "warn" ? "text-alert" : "text-muted")}>
                      {step.text}
                    </span>
                  </span>
                </button>
                {step.action && (
                  // On a phone the button sits under the words, so the arrow keeps its place on every row.
                  <span className="max-sm:order-last max-sm:basis-full max-sm:pl-11">
                    <StepButton
                      action={step.action}
                      tone={step.state === "warn" ? "action" : "quiet"}
                      controls={controls}
                    />
                  </span>
                )}
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={panelId}
                  aria-label={`Controls for ${label}`}
                  onClick={() => toggle(step.key)}
                  className="grid size-11 shrink-0 place-items-center rounded-lg text-muted hover:bg-raised hover:text-text"
                >
                  <ChevronDown className={cn("size-4 transition-transform duration-base", isOpen && "rotate-180")} />
                </button>
              </div>
              {step.progress && (
                <div className="pb-3 pl-11">
                  <ProgressBar {...step.progress} label={label} />
                </div>
              )}
              {isOpen && (
                <div id={panelId} role="region" aria-label={`${label} controls`} className="pb-3">
                  <StepPanel step={step} libraries={libraries} />
                </div>
              )}
            </li>
          );
        })}
      </ol>
      {controls.error && (
        <Status kind="error" className="mt-2">
          {controls.error.message}
        </Status>
      )}
    </Card>
  );
}
