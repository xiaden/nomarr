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
  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  // Proves: the run says that it is waiting and continues, with its progress kept, when the workers are idle
  it("treats a run that waits for analysis as a run, so Stop stays offered", () => {
    const waiting = { ...ready, build: { ...ready.build, running: true, waiting_for_analysis: true } };
    expect(textSearchState(waiting)).toBe("waiting-for-analysis");
    expect(textSearchState({ ...waiting, build: { ...waiting.build, waiting_for_analysis: false } })).toBe("running");
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  // Proves: lists it under what needs a person when it was stopped or failed
  it("says stopped only while songs are still missing", () => {
    const stopped = { ...ready, build: { ...ready.build, mode: "stopped" as const } };
    expect(textSearchState({ ...stopped, missing: 7 })).toBe("stopped");
    expect(textSearchState({ ...stopped, unreadable: 2 })).toBe("only-unreadable");
  });

  // Spec: 20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c
  // Proves: lists it under what needs a person when it was stopped or failed
  it("says given up only while songs are missing, and not after the last song was made", () => {
    const failed = { ...ready, build: { ...ready.build, error: "disk full", gave_up: true } };
    expect(textSearchState({ ...failed, missing: 12 })).toBe("gave-up");
    expect(textSearchState(failed)).toBe("ready");
  });
});
