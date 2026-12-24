import { describe, expect, it } from "vitest";

import { type TextSearchStatus, textSearchState } from "./textSearch";

const ready: TextSearchStatus = {
  installed: true,
  ready: true,
  missing: 0,
  with_vector: 10,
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

describe("text search state", () => {
  // Spec: 20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority
  // Proves: It runs at the lowest priority, and is ended while an analysis worker has work, with its progress kept because every vector is stored by itself.
  it("treats a run that waits for analysis as a run, so Stop stays offered", () => {
    const waiting = { ...ready, build: { ...ready.build, running: true, waiting_for_analysis: true } };
    expect(textSearchState(waiting)).toBe("waiting-for-analysis");
    expect(textSearchState({ ...waiting, build: { ...waiting.build, waiting_for_analysis: false } })).toBe("running");
  });

  // Spec: 20261224-131634-nomarr-keeps-every-song-searchable-by-itself-without-getting-in-the-way-
  // Proves: Songs without a current one get it from a background run that Nomarr starts on its own, also after a restart, until a person stops it.
  it("says stopped only while songs are still missing", () => {
    const stopped = { ...ready, build: { ...ready.build, mode: "stopped" as const } };
    expect(textSearchState({ ...stopped, missing: 7 })).toBe("stopped");
    expect(textSearchState({ ...stopped, unreadable: 2 })).toBe("only-unreadable");
  });

  // Spec: 20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls
  // Proves: What needs a person is listed with the button that solves it.
  it("says given up only while songs are missing, and not after the last song was made", () => {
    const failed = { ...ready, build: { ...ready.build, error: "disk full", gave_up: true } };
    expect(textSearchState({ ...failed, missing: 12 })).toBe("gave-up");
    expect(textSearchState(failed)).toBe("ready");
  });
});
