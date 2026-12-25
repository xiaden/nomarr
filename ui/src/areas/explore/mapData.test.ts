import { describe, expect, it } from "vitest";

import { type SpacePoints, matchPoints, pointsFetchDelay } from "./mapData";

/** Points on the diagonal of the cube: one number says where each is. */
const points = (token: string, ...at: number[]): SpacePoints => ({
  token,
  x: Float32Array.from(at),
  y: Float32Array.from(at),
  z: Float32Array.from(at),
});

describe("what arrived on the map", () => {
  const before = points("7-3", 0.1, 0.5, 0.9);
  const match = (now: SpacePoints) => {
    const from = matchPoints(before, now);
    return from && [...from];
  };

  // Spec: 20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there
  // Proves: Songs that arrived since the last read are drawn as new dots and no other dot moves.
  it("finds an arrived song wherever it sits in the list, though the token's revision went up", () => {
    expect(match(points("8-4", 0.1, 0.3, 0.5, 0.9))).toEqual([0, -1, 1, 2]);
  });

  // Spec: 20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there
  // Proves: Songs that arrived since the last read are drawn as new dots and no other dot moves
  it("marks nothing as arrived when nothing changed or a song was removed", () => {
    expect(match(before)).toEqual([0, 1, 2]);
    expect(match(points("8-2", 0.1, 0.9))).toEqual([0, 2]);
  });

  // Spec: 20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there
  // Proves: Songs that arrived since the last read are drawn as new dots and no other dot moves.
  it("knows a map that was drawn again, whatever its size", () => {
    expect(match(points("8-4", 0.2, 0.6, 0.8, 0.3))).toBeNull();
  });
});

describe("how soon the points are read again", () => {
  // Spec: 20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there
  // Proves: The page asks for new points only while it is shown, and at most every 10 seconds.
  it("reads at once the first time, then waits out the rest of the gap", () => {
    expect(pointsFetchDelay(1000, null, 10_000)).toBe(0);
    expect(pointsFetchDelay(4000, 1000, 10_000)).toBe(7000);
    expect(pointsFetchDelay(20_000, 1000, 10_000)).toBe(0);
  });
});
