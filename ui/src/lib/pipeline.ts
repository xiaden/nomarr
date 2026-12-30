import { useLibraries } from "./libraries";
import { anySongReady, describePipeline, needsYou, STEP_KEYS, type PipelineStep } from "./pipelineSteps";
import { describeLibrary } from "./stage";
import { useStatus } from "./status";
import { useTextSearchStatus } from "./textSearch";

/**
 * Everything Home and the top bar say about the pipeline, from the live status and the text search status.
 * One place, so the activity line and Home never disagree.
 */
export function usePipeline() {
  const libraries = useLibraries();
  const snapshot = useStatus();
  const search = useTextSearchStatus();
  const steps: PipelineStep[] = describePipeline({
    libraries: libraries.data,
    snapshot,
    search: search.data,
  });
  const attention = needsYou(steps);
  const busyStep = steps.find((step) => step.state === "active");
  // A scan or write that was never started also needs the person, though no step is marked as a warning.
  const unscanned = (libraries.data ?? []).filter((library) => {
    const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
    return describeLibrary(library, status, snapshot).next === "scan";
  });
  return {
    libraries,
    snapshot,
    search,
    steps,
    attention,
    busyStep,
    unscanned,
    songReady: anySongReady({ libraries: libraries.data, snapshot, search: search.data }),
    stepOf: (key: (typeof STEP_KEYS)[number]) => steps.find((step) => step.key === key)!,
  };
}
