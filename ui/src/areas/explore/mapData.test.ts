import { describe, expect, it } from "vitest";

import { type SpacePoints, mapCardState, matchPoints, pointsFetchDelay } from "./mapData";

/** Points on the diagonal of the cube: one number says where each is. */
const points = (token: string, ...at: number[]): SpacePoints => ({
  token,
  x: Float32Array.from(at),
  y: Float32Array.from(at),
  z: Float32Array.from(at),
});

// Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
describe("what arrived on the map", () => {
  const before = points("7-3", 0.1, 0.5, 0.9);
  const match = (now: SpacePoints) => {
    const from = matchPoints(before, now);
    return from && [...from];
  };

  it("finds an arrived song wherever it sits in the list, though the token's revision went up", () => {
    expect(match(points("8-4", 0.1, 0.3, 0.5, 0.9))).toEqual([0, -1, 1, 2]);
  });

  it("counts a song that lands exactly on an old dot as arrived", () => {
    expect(match(points("8-4", 0.1, 0.5, 0.5, 0.9))).toEqual([0, 1, -1, 2]);
  });

  it("marks nothing as arrived when nothing changed or a song was removed", () => {
    expect(match(before)).toEqual([0, 1, 2]);
    expect(match(points("8-2", 0.1, 0.9))).toEqual([0, 2]);
  });

  it("knows a map that was drawn again, whatever its size", () => {
    expect(match(points("8-4", 0.2, 0.6, 0.8, 0.3))).toBeNull();
  });
});

// Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
describe("how soon the points are read again", () => {
  it("reads at once the first time, then waits out the rest of the gap", () => {
    expect(pointsFetchDelay(1000, null, 10_000)).toBe(0);
    expect(pointsFetchDelay(4000, 1000, 10_000)).toBe(7000);
    expect(pointsFetchDelay(20_000, 1000, 10_000)).toBe(0);
  });
});

// Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
describe("what Home's map card shows", () => {
  const status = (over: Record<string, unknown>) =>
    ({ ready: false, build: { running: false, error: null }, ...over }) as Parameters<typeof mapCardState>[0];

  it("tells the four states apart", () => {
    expect(mapCardState(undefined)).toBe("loading");
    expect(mapCardState(status({}))).toBe("none");
    expect(mapCardState(status({ build: { running: true, error: null } }))).toBe("building");
    expect(mapCardState(status({ build: { running: false, error: "disk full" } }))).toBe("failed");
    expect(mapCardState(status({ ready: true, build: { running: true, error: null } }))).toBe("ready");
  });
});
