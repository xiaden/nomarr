import type { Library } from "./libraries";
import type { LibraryStatus, StatusSnapshot } from "./status";
import { formatCount } from "@/lib/format";

export type StageKey = "scan" | "analyse" | "calibrate" | "write";
export type StepState = "waiting" | "active" | "done" | "skipped";

export interface StageView {
  /** One plain-language sentence for the happy path. */
  headline: string;
  detail?: string;
  progress?: { done: number; total: number; unknown?: boolean };
  steps: Record<StageKey, StepState>;
  /** The obvious next thing to do, if any. */
  next?: "scan" | "write";
  busy: boolean;
}

const n = (value: number) => formatCount(value);

/** Turn a library's live pipeline state into what the UI says about it. */
export function describeLibrary(
  library: Library,
  status: LibraryStatus | undefined,
  snapshot?: StatusSnapshot,
): StageView {
  const p = status?.pipeline;
  const writesOff = library.file_write_mode === "none";
  const steps: Record<StageKey, StepState> = {
    scan: p?.scan_state === "scanned" ? "done" : p?.scan_state === "scanning" ? "active" : "waiting",
    analyse: p?.ml_state === "ML_processed" ? "done" : p?.ml_state === "ML_processing" ? "active" : "waiting",
    calibrate:
      p?.calibration_state === "calibrated" ? "done" : p?.calibration_state === "calibrating" ? "active" : "waiting",
    write: writesOff
      ? "skipped"
      : p?.tag_write_state === "written"
        ? "done"
        : p?.tag_write_state === "writing"
          ? "active"
          : "waiting",
  };

  if (!p) return { headline: "Connecting…", steps, busy: false };

  if (steps.scan === "active") {
    const scan = status?.scan;
    return {
      headline: "Reading your files",
      // While the folder walk runs, files_found counts up and nothing is checked yet:
      // show the growing count and a moving bar, then "X of Y checked" once checking starts.
      detail: scan?.files_processed
        ? `${n(scan.files_processed)} of ${n(scan.files_found)} files checked`
        : scan?.files_found
          ? `Finding your files… ${n(scan.files_found)} found`
          : "Finding your files…",
      progress: scan?.files_processed
        ? { done: scan.files_processed, total: scan.files_found }
        : { done: 0, total: 0, unknown: true },
      steps,
      busy: true,
    };
  }
  if (steps.analyse === "active") {
    const left = p.untagged_count ?? 0;
    const total = Math.max(library.file_count ?? 0, left);
    return {
      headline: "Listening to your music",
      detail: `${n(left)} song${left === 1 ? "" : "s"} left to analyse`,
      progress: total ? { done: total - left, total } : undefined,
      steps,
      busy: true,
    };
  }
  if (steps.calibrate === "active" || snapshot?.calibration.generating || snapshot?.calibration.applying) {
    const apply = snapshot?.calibration.apply_progress;
    return {
      headline: "Calibrating moods",
      detail:
        snapshot?.calibration.applying && apply?.total
          ? `${n(apply.done)} of ${n(apply.total)} songs updated`
          : undefined,
      progress: snapshot?.calibration.applying && apply?.total ? { done: apply.done, total: apply.total } : undefined,
      steps: { ...steps, calibrate: "active" },
      busy: true,
    };
  }
  if (steps.write === "active") {
    const left = p.pending_write_count ?? 0;
    return {
      headline: "Writing tags into your files",
      detail: `${n(left)} file${left === 1 ? "" : "s"} left`,
      progress:
        (library.file_count ?? 0)
          ? { done: Math.max((library.file_count ?? 0) - left, 0), total: library.file_count ?? 0 }
          : undefined,
      steps,
      busy: true,
    };
  }
  if (steps.scan === "waiting") {
    return { headline: "Not scanned yet", steps, next: "scan", busy: false };
  }
  if (
    steps.analyse === "done" &&
    steps.calibrate === "done" &&
    steps.write === "waiting" &&
    (p.pending_write_count ?? 0) > 0
  ) {
    return {
      headline: "Analysed — tags ready to write",
      detail: `${n(p.pending_write_count ?? 0)} files have tags waiting to be written`,
      steps,
      next: "write",
      busy: false,
    };
  }
  if (steps.analyse === "done" && steps.calibrate === "done") {
    return {
      headline: writesOff ? "Up to date (tags kept in Nomarr only)" : "Up to date",
      detail: `${n(library.file_count ?? 0)} songs analysed${writesOff ? "" : " and tagged"}`,
      steps,
      busy: false,
    };
  }
  if (snapshot?.calibration.generation_error) {
    return {
      headline: "Calibration failed",
      detail: snapshot.calibration.generation_error,
      steps,
      busy: false,
    };
  }
  return { headline: "Waiting for the next step", steps, busy: false };
}

export const STAGES: { key: StageKey; label: string }[] = [
  { key: "scan", label: "Read files" },
  { key: "analyse", label: "Analyse" },
  { key: "calibrate", label: "Calibrate" },
  { key: "write", label: "Write tags" },
];
