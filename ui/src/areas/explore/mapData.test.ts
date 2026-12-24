import { describe, expect, it } from "vitest";

import { type MapPoints, mapCardState, pointsFetchDelay, withArrivalsLast } from "./mapData";

const points = (token: string, ...xy: number[]): MapPoints => ({
  token,
  x: Float32Array.from(xy.filter((_, i) => i % 2 === 0)),
  y: Float32Array.from(xy.filter((_, i) => i % 2 === 1)),
});

// Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
describe("what arrived on the map", () => {
  const before = points("7-3", 0.1, 0.1, 0.5, 0.5, 0.9, 0.9);

  it("puts an arrived song last wherever it sits in the list, though the token's revision went up", () => {
    const grown = withArrivalsLast(before, points("8-4", 0.1, 0.1, 0.3, 0.7, 0.5, 0.5, 0.9, 0.9));
    expect(grown?.arrived).toBe(1);
    expect([...grown!.points.x].map((v) => v.toFixed(1))).toEqual(["0.1", "0.5", "0.9", "0.3"]);
    expect(grown?.points.token).toBe("8-4");
  });

  it("counts a song that lands exactly on an old dot as arrived", () => {
    expect(withArrivalsLast(before, points("8-4", 0.1, 0.1, 0.5, 0.5, 0.5, 0.5, 0.9, 0.9))?.arrived).toBe(1);
  });

  it("marks nothing as arrived when nothing changed or a song was removed", () => {
    expect(withArrivalsLast(before, before)?.arrived).toBe(0);
    expect(withArrivalsLast(before, points("8-2", 0.1, 0.1, 0.9, 0.9))?.arrived).toBe(0);
  });

  it("knows a map that was drawn again, whatever its size", () => {
    expect(withArrivalsLast(before, points("8-4", 0.2, 0.1, 0.6, 0.5, 0.8, 0.9, 0.3, 0.3))).toBeNull();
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
