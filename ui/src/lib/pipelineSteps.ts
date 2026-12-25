import { WRITE_FAILED, searchStep } from "@/copy/pipeline";

import { formatCount } from "./format";
import type { Library } from "./libraries";
import { describeLibrary, type StageKey } from "./stage";
import type { StatusSnapshot } from "./status";
import { type TextSearchStatus, textSearchState } from "./textSearch";

/** The pipeline's five steps, in the order they can finish. Prepare search is not per library, and needs Analyse only. */
export type StepKey = StageKey | "search";
export const STEP_KEYS: readonly StepKey[] = ["scan", "analyse", "search", "calibrate", "write"];

/** `warn` needs the person; `off` is a step the person turned off; `waiting` starts by itself later. */
export type StepTone = "done" | "active" | "waiting" | "warn" | "off";

/** The one button a step shows beside its name. */
export type StepAction = "scan" | "write" | "search-continue" | "search-retry";

export interface PipelineStep {
  key: StepKey;
  state: StepTone;
  text: string;
  progress?: { done: number; total: number; unknown?: boolean };
  action?: StepAction;
  /** For `warn` steps: the title and detail shown under "Needs you". */
  attention?: { title: string; detail: string };
}

export interface PipelineInput {
  libraries: readonly Library[] | undefined;
  snapshot: StatusSnapshot | undefined;
  search: TextSearchStatus | undefined;
  /** When calibration last ran (the calibration status's `last_run`). */
  calibratedAt?: number | null;
  /** Songs with edits from Curate that are not in the files yet. */
  curateWaiting?: number;
  now?: number;
}

const n = formatCount;

/** "12 min ago", "3 hours ago", "2 days ago". */
export function ago(iso: string | null | undefined, now = Date.now()): string | undefined {
  if (!iso) return undefined;
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return undefined;
  const minutes = Math.max(0, Math.round((now - then) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  return `${Math.round(hours / 24)} days ago`;
}

/** Write outcomes that mean files were left unwritten for a reason (the others are fine or still going). */
const WRITE_TROUBLE = new Set(["failed", "partial", "conflict", "indeterminate", "raced"]);

function searchStepOf(search: TextSearchStatus | undefined): PipelineStep {
  if (!search) return { key: "search", state: "waiting", text: "Checking…" };
  if (!search.installed) return { key: "search", state: "off", text: searchStep.notInstalled };
  const total = search.with_vector + search.missing;
  const state = textSearchState(search);
  const { build } = search;
  switch (state) {
    case "running":
      return {
        key: "search",
        state: "active",
        text: searchStep.running(build.done, build.total),
        progress: { done: build.done, total: build.total },
      };
    case "waiting-for-analysis":
      return {
        key: "search",
        state: "waiting",
        text: searchStep.waitingForAnalysis(build.done, build.total),
        progress: { done: build.done, total: build.total },
      };
    case "stopped":
      return {
        key: "search",
        state: "warn",
        text: searchStep.stopped(search.with_vector, total),
        progress: { done: search.with_vector, total },
        action: "search-continue",
        attention: { title: searchStep.partTitle, detail: searchStep.stoppedDetail(search.missing) },
      };
    case "gave-up":
      return {
        key: "search",
        state: "warn",
        text: searchStep.failed(build.error ?? "no reason was given."),
        progress: { done: search.with_vector, total },
        action: "search-retry",
        attention: { title: searchStep.failedTitle, detail: `${build.error ?? ""} ${searchStep.gaveUp}`.trim() },
      };
    case "waiting-retry":
      return {
        key: "search",
        state: "active",
        text: `${searchStep.failed(build.error ?? "no reason was given.")} ${searchStep.retrying}`,
        progress: { done: search.with_vector, total },
      };
    case "only-unreadable":
      return {
        key: "search",
        state: "warn",
        text: searchStep.unreadable(search.unreadable),
        action: "search-retry",
        attention: { title: searchStep.partTitle, detail: searchStep.unreadable(search.unreadable) },
      };
    case "updating-by-itself":
    case "about-to-start":
      return {
        key: "search",
        state: "active",
        text: searchStep.byItself(search.missing),
        progress: total ? { done: search.with_vector, total } : undefined,
      };
    case "none-analysed":
      return { key: "search", state: "waiting", text: searchStep.waiting };
    default:
      return {
        key: "search",
        state: "done",
        text: searchStep.readyCount(search.with_vector),
      };
  }
}

/**
 * What each of the five steps says about the whole installation: all libraries together, in plain words.
 * Per-library detail stays in `describeLibrary`; this adds up what Home shows in one line per step.
 */
export function describePipeline(input: PipelineInput): PipelineStep[] {
  const { libraries = [], snapshot, search } = input;
  const now = input.now ?? Date.now();
  const views = libraries.map((library) => {
    const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
    return { library, status, view: describeLibrary(library, status, snapshot) };
  });
  if (!snapshot || views.some(({ status }) => !status?.pipeline)) {
    const wait = { state: "waiting" as const, text: "Checking where your library is up to…" };
    return STEP_KEYS.map((key) => (key === "search" ? searchStepOf(search) : { key, ...wait }));
  }

  const songs = libraries.reduce((sum, library) => sum + (library.file_count ?? 0), 0);
  const named = (list: typeof views) => list.map(({ library }) => library.name).join(", ");

  // Read files
  const scanning = views.filter(({ view }) => view.steps.scan === "active");
  const unscanned = views.filter(({ view }) => view.steps.scan === "waiting");
  const scanFailed = views.find(({ status, view }) => status?.scan?.error && !view.busy);
  let read: PipelineStep;
  if (scanning.length > 0) {
    const found = scanning.reduce((sum, { status }) => sum + (status?.scan?.files_found ?? 0), 0);
    const checked = scanning.reduce((sum, { status }) => sum + (status?.scan?.files_processed ?? 0), 0);
    read = {
      key: "scan",
      state: "active",
      text: checked
        ? `${n(checked)} of ${n(found)} files checked.`
        : found
          ? `Finding your files… ${n(found)} found.`
          : "Finding your files…",
      progress: checked ? { done: checked, total: found } : { done: 0, total: 0, unknown: true },
    };
  } else if (scanFailed) {
    read = {
      key: "scan",
      state: "warn",
      text: `The last scan of ${scanFailed.library.name} failed.`,
      action: "scan",
      attention: {
        title: `${scanFailed.library.name} could not be read`,
        detail: scanFailed.status?.scan?.error ?? "",
      },
    };
  } else if (unscanned.length > 0) {
    read = {
      key: "scan",
      state: "waiting",
      text: `${named(unscanned)} ${unscanned.length === 1 ? "has" : "have"} not been read yet.`,
      action: "scan",
    };
  } else {
    const latest = libraries
      .map((library) => library.scanned_at)
      .filter((at): at is string => Boolean(at))
      .sort()
      .at(-1);
    const when = ago(latest, now);
    read = {
      key: "scan",
      state: "done",
      text: `${n(songs)} ${songs === 1 ? "song" : "songs"} in ${libraries.length} ${libraries.length === 1 ? "library" : "libraries"}.${when ? ` Checked ${when}.` : ""}`,
      action: "scan",
    };
  }

  // Analyse
  const listening = views.filter(({ view }) => view.steps.analyse === "active");
  const left = views.reduce((sum, { status }) => sum + (status?.pipeline?.untagged_count ?? 0), 0);
  const analysedDone = views.every(({ view }) => view.steps.analyse === "done");
  let analyse: PipelineStep;
  if (listening.length > 0) {
    analyse = {
      key: "analyse",
      state: "active",
      text: `${n(Math.max(songs - left, 0))} of ${n(songs)} songs listened to.`,
      progress: songs ? { done: Math.max(songs - left, 0), total: songs } : undefined,
    };
  } else if (analysedDone) {
    analyse = { key: "analyse", state: "done", text: `All ${n(songs)} songs listened to.` };
  } else if (scanning.length > 0 || unscanned.length > 0) {
    analyse = { key: "analyse", state: "waiting", text: "Starts when your files are read." };
  } else {
    analyse = {
      key: "analyse",
      state: "waiting",
      text: `${n(left)} ${left === 1 ? "song" : "songs"} still to listen to.`,
    };
  }

  // Calibrate
  const calibration = snapshot.calibration;
  const calibrating =
    views.some(({ view }) => view.steps.calibrate === "active") || calibration.generating || calibration.applying;
  let calibrate: PipelineStep;
  if (calibration.error && !calibrating) {
    calibrate = {
      key: "calibrate",
      state: "warn",
      text: `Calibration failed: ${calibration.error}`,
      attention: { title: "Calibration failed", detail: calibration.error },
    };
  } else if (calibrating) {
    const apply = calibration.apply_progress;
    calibrate =
      calibration.applying && apply.total
        ? {
            key: "calibrate",
            state: "active",
            text: `Deciding moods: ${n(apply.done)} of ${n(apply.total)} songs.`,
            progress: { done: apply.done, total: apply.total },
          }
        : {
            key: "calibrate",
            state: "active",
            text: "Measuring your library.",
            progress: { done: 0, total: 0, unknown: true },
          };
  } else if (views.every(({ view }) => view.steps.calibrate === "done")) {
    const since = input.calibratedAt ? new Date(input.calibratedAt) : undefined;
    const valid = since && !Number.isNaN(since.getTime());
    calibrate = {
      key: "calibrate",
      state: "done",
      text: valid
        ? `Up to date since ${since.toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}.`
        : "Up to date.",
    };
  } else {
    calibrate = { key: "calibrate", state: "waiting", text: "Starts when analysis has finished." };
  }

  // Write tags
  const writers = views.filter(({ library }) => library.file_write_mode !== "none");
  const waitingFiles = writers.reduce((sum, { status }) => sum + (status?.pipeline?.pending_write_count ?? 0), 0);
  const edits = input.curateWaiting ?? 0;
  const troubled = writers.find(({ status }) => WRITE_TROUBLE.has(status?.pipeline?.write_outcome ?? ""));
  let write: PipelineStep;
  if (libraries.length > 0 && writers.length === 0) {
    write = { key: "write", state: "off", text: "Your files are not changed. Results stay inside Nomarr." };
  } else if (writers.some(({ view }) => view.steps.write === "active")) {
    write = {
      key: "write",
      state: "active",
      text: `${n(waitingFiles)} ${waitingFiles === 1 ? "file" : "files"} left.`,
    };
  } else if (troubled) {
    write = {
      key: "write",
      state: "warn",
      text: WRITE_FAILED.title,
      action: "write",
      attention: { title: `${WRITE_FAILED.title} in ${troubled.library.name}`, detail: WRITE_FAILED.detail },
    };
  } else if (waitingFiles > 0 && !(analyse.state === "done" && calibrate.state === "done")) {
    write = { key: "write", state: "waiting", text: "Waits for Calibrate." };
  } else if (waitingFiles > 0) {
    write = {
      key: "write",
      state: "waiting",
      text: `${n(waitingFiles)} ${waitingFiles === 1 ? "file waits" : "files wait"} to be written.`,
      action: "write",
    };
  } else if (edits > 0) {
    // Curate edits wait for the person's say-so; the step's own work is done, and the button is there.
    write = {
      key: "write",
      state: "done",
      text: `Analysis results are written. ${n(edits)} ${edits === 1 ? "edit" : "edits"} from Curate ${edits === 1 ? "is" : "are"} not in your files yet.`,
      action: "write",
    };
  } else if (!(analyse.state === "done" && calibrate.state === "done")) {
    // Nothing waits yet because nothing has been analysed yet: that is not the same as done.
    write = { key: "write", state: "waiting", text: "Waits for Calibrate." };
  } else {
    write = { key: "write", state: "done", text: "Up to date." };
  }

  const search_ = searchStepOf(search);
  if (search_.state === "done" && search && !analysedDone) {
    // Songs join the index in groups while the analysis goes on.
    search_.state = analyse.state === "active" ? "active" : "waiting";
    search_.text = searchStep.filling(search.with_vector, songs);
    search_.progress = songs ? { done: Math.min(search.with_vector, songs), total: songs } : undefined;
  }
  return [read, analyse, search_, calibrate, write];
}

/**
 * Whether Nomarr has finished listening to any song. The server counts the songs left only while it is listening, so a
 * missing count says nothing: a library that is done has all its songs ready, and otherwise a song prepared for search
 * is the proof, because only a song that was listened to can be.
 */
export function anySongReady({ libraries = [], snapshot, search }: Omit<PipelineInput, "now">): boolean {
  if ((search?.with_vector ?? 0) > 0) return true;
  return libraries.some((library) => {
    const pipeline = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid)?.pipeline;
    const files = library.file_count ?? 0;
    if (pipeline?.ml_state === "ML_processed") return files > 0;
    return pipeline?.ml_state === "ML_processing" && pipeline.untagged_count != null && files > pipeline.untagged_count;
  });
}

/** The steps that need the person, in step order. */
export function needsYou(steps: readonly PipelineStep[]): PipelineStep[] {
  return steps.filter((step) => step.state === "warn" && step.attention);
}
