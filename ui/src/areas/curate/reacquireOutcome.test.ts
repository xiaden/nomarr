import { describe, expect, it } from "vitest";

import { albumCanBeSent, albumOutcome } from "./reacquireOutcome";

const song = (outcome: string | null, detail: string | null = null) => ({ outcome, detail });

describe("The outcome an album row shows", () => {
  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: The list shows which albums were already sent and what came of them.
  it("is the one in progress first, then a failure, then done", () => {
    expect(albumOutcome([song("grabbed"), song("no_lossless", "none"), song("in_line")])?.outcome).toBe("in_line");
    expect(albumOutcome([song("grabbed"), song("failed", "boom"), song("grabbed")])).toEqual(song("failed", "boom"));
    expect(albumOutcome([song(null), song("grabbed", "A - B [FLAC]")])).toEqual(song("grabbed", "A - B [FLAC]"));
    expect(albumOutcome([song("arrived"), song("failed", "boom")])).toEqual(song("failed", "boom"));
    expect(albumOutcome([song(null), song(null)])).toBeNull();
  });

  // Spec: 20261224-131634-a-song-flagged-for-re-acquiring-can-be-sent-to-lidarr-in-one-action-with
  // Proves: The list shows which albums were already sent and what came of them.
  it("can be sent when it never was or did not work, not while it is on its way", () => {
    const canBeSent = (...outcomes: (string | null)[]) => albumCanBeSent(albumOutcome(outcomes.map((o) => song(o))));
    expect(canBeSent(null, null)).toBe(true);
    expect(canBeSent("grabbed", "failed", null)).toBe(true);
    expect(canBeSent("failed", "in_line")).toBe(false);
    expect(canBeSent("grabbed", "grabbed")).toBe(false);
    expect(canBeSent("grabbed", null)).toBe(false); // the album is downloading, the unsent song with it
  });
});
