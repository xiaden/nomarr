import { describe, expect, it } from "vitest";

import type { Library } from "./libraries";
import { describePipeline, needsYou, type PipelineInput } from "./pipelineSteps";
import type { LibraryStatus, StatusSnapshot } from "./status";
import type { TextSearchStatus } from "./textSearch";

const NOW = Date.parse("2026-12-24T12:00:00Z");

const library = {
  library_uuid: "u1",
  name: "Music",
  file_count: 4000,
  file_write_mode: "minimal",
  watch_mode: "poll",
  scanned_at: "2026-12-24T11:48:00Z",
} as Library;

type Pipeline = NonNullable<LibraryStatus["pipeline"]>;
const done: Pipeline = {
  scan_state: "scanned",
  ml_state: "ML_processed",
  tag_write_state: "written",
  untagged_count: 0,
  pending_write_count: 0,
  write_outcome: null,
  library_auto_write: true,
  file_write_mode: "minimal",
};

function snapshot(pipeline: Partial<Pipeline>): StatusSnapshot {
  return {
    libraries: [{ library_uuid: "u1", name: "Music", pipeline: { ...done, ...pipeline }, scan: null }],
    calibration: { error: null, applying: false, apply_progress: { done: 0, total: 0 } },
  };
}

const ready: TextSearchStatus = {
  installed: true,
  ready: true,
  missing: 0,
  with_vector: 4000,
  unreadable: 0,
  libraries: [],
  build: {
    running: false,
    waiting_for_analysis: false,
    done: 0,
    total: 0,
    skipped: 0,
    error: null,
    gave_up: false,
    mode: "on",
    waiting_retry: false,
  },
};

function steps(pipeline: Partial<Pipeline>, rest: Partial<PipelineInput> = {}) {
  return describePipeline({
    libraries: [library],
    snapshot: snapshot(pipeline),
    search: ready,
    now: NOW,
    ...rest,
  });
}

describe("pipeline steps", () => {
  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Each says its state in words with real counts, added up over all libraries;
  it("says every step is done, with when the files were last checked", () => {
    const all = steps({});
    expect(all.map((step) => step.key)).toEqual(["scan", "analyse", "search", "write"]);
    expect(all.every((step) => step.state === "done")).toBe(true);
    expect(all[0].text).toBe("4,000 songs in 1 library. Checked 12 min ago.");
    expect(all[1].text).toBe("All 4,000 songs listened to.");
    expect(all[2].text).toBe("All 4,000 songs can be found by description.");
    expect(needsYou(all)).toEqual([]);
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: while a step runs the ones after it wait, except Prepare search, which fills up while songs are analysed.
  it("shows analysis progress and leaves the later steps waiting", () => {
    const all = steps({ ml_state: "ML_processing", untagged_count: 2760 }, { search: { ...ready, with_vector: 1200 } });
    expect(all[1]).toMatchObject({ state: "active", text: "1,240 of 4,000 songs listened to." });
    expect(all[1].progress).toEqual({ done: 1240, total: 4000 });
    // Prepare search fills up while songs are analysed, and does not claim songs it does not have.
    expect(all[2]).toMatchObject({ state: "active", progress: { done: 1200, total: 4000 } });
    expect(all[2].text).toBe("1,200 of 4,000 songs ready. More join every few minutes.");
    // Nothing is queued for writing yet, which is not the same as everything being written.
    expect(all[3]).toMatchObject({ state: "waiting", text: "Waits for Analyse." });
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: What needs a person is listed with the button that solves it.
  it("marks Write tags as needing the person when a write left files behind", () => {
    const all = steps({ write_outcome: "partial", pending_write_count: 37, tag_write_state: "pending" });
    expect(all[3].state).toBe("warn");
    expect(needsYou(all).map((step) => step.key)).toEqual(["write"]);
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Write tags is off, not waiting, in a library where Nomarr may not write.
  it("calls Write tags off when no library may be written", () => {
    const all = describePipeline({
      libraries: [{ ...library, file_write_mode: "none" }],
      snapshot: snapshot({ file_write_mode: "none" }),
      search: ready,
      now: NOW,
    });
    expect(all[3].state).toBe("off");
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: Updating moods after a change is shown under Analyse, not as a step.
  it("shows a mood update under Analyse and makes Write tags wait for it", () => {
    const base = snapshot({ pending_write_count: 5, tag_write_state: "pending" });
    const updating: StatusSnapshot = {
      ...base,
      calibration: { error: null, applying: true, apply_progress: { done: 1200, total: 4000 } },
    };
    const all = steps({ pending_write_count: 5, tag_write_state: "pending" }, { snapshot: updating });
    expect(all.map((step) => step.key)).toEqual(["scan", "analyse", "search", "write"]);
    expect(all[1]).toMatchObject({
      state: "active",
      text: "Updating moods: 1,200 of 4,000 songs.",
      progress: { done: 1200, total: 4000 },
    });
    expect(all[3]).toMatchObject({ state: "waiting", text: "Waits for Analyse." });
  });

  // Spec: 20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed
  // Proves: A song that cannot be decided stays waiting, and Home shows that with the reason
  it("shows the reason under Analyse when moods could not be decided", () => {
    const failed: StatusSnapshot = {
      ...snapshot({}),
      calibration: { error: "2 songs have no stored scores", applying: false, apply_progress: { done: 0, total: 0 } },
    };
    const all = steps({}, { snapshot: failed });
    expect(all[1]).toMatchObject({ state: "warn", attention: { detail: "2 songs have no stored scores" } });
    expect(needsYou(all).map((step) => step.key)).toEqual(["analyse"]);
  });

  // Spec: 20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-
  // Proves: What still waits to be written can always be seen.
  it("says Curate edits are waiting without calling the step late", () => {
    const all = steps({}, { curateWaiting: 12 });
    expect(all[3]).toMatchObject({ state: "done", action: "write" });
    expect(all[3].text).toBe("Analysis results are written. 12 edits from Curate are not in your files yet.");
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: What needs a person is listed with the button that solves it.
  it("shows a stopped search as needing the person, with Continue", () => {
    const stopped: TextSearchStatus = {
      ...ready,
      with_vector: 2480,
      missing: 1520,
      build: { ...ready.build, mode: "stopped" },
    };
    const all = steps({}, { search: stopped });
    expect(all[2]).toMatchObject({
      state: "warn",
      text: "Stopped at 2,480 of 4,000 songs.",
      action: "search-continue",
    });
    expect(needsYou(all)).toHaveLength(1);
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: What needs a person is listed with the button that solves it.
  it("offers Scan now for a library that was never read", () => {
    const all = steps({ scan_state: "never", ml_state: "pending" });
    expect(all[0]).toMatchObject({ state: "waiting", action: "scan" });
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: added up over all libraries
  it("adds up several libraries", () => {
    const kids = { ...library, library_uuid: "u2", name: "Kids", file_count: 360 } as Library;
    const both: StatusSnapshot = {
      ...snapshot({}),
      libraries: [
        { library_uuid: "u1", name: "Music", pipeline: done, scan: null },
        { library_uuid: "u2", name: "Kids", pipeline: done, scan: null },
      ],
    };
    const all = describePipeline({ libraries: [library, kids], snapshot: both, search: ready, now: NOW });
    expect(all[0].text).toBe("4,360 songs in 2 libraries. Checked 12 min ago.");
  });
});
