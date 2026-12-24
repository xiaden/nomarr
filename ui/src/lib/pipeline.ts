import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import { useCalibration } from "./calibration";
import { useLibraries } from "./libraries";
import { anySongReady, describePipeline, needsYou, STEP_KEYS, type PipelineStep } from "./pipelineSteps";
import { describeLibrary } from "./stage";
import { useStatus } from "./status";
import { useTextSearchStatus } from "./textSearch";

/** Songs with edits from Curate that are not in the files yet (the same read Curate makes). */
export function useCurateWaiting() {
  return useQuery({
    queryKey: ["curate", "pending"],
    queryFn: async () => unwrap(await api.GET("/api/web/tag-curation/pending-count")),
  });
}

/**
 * Everything Home and the top bar say about the pipeline, from the live status, the text search status, the
 * calibration status and Curate's waiting edits. One place, so the activity line and Home never disagree.
 */
export function usePipeline() {
  const libraries = useLibraries();
  const snapshot = useStatus();
  const search = useTextSearchStatus();
  const calibration = useCalibration().status;
  const curate = useCurateWaiting();
  const steps: PipelineStep[] = describePipeline({
    libraries: libraries.data,
    snapshot,
    search: search.data,
    calibratedAt: calibration.data?.last_run,
    curateWaiting: curate.data?.count ?? 0,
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
