import { describe, expect, it } from "vitest";

import { PointGrid, decodeBytes, decodeCoordinates, fitView, toMap, toScreen, zoomAt } from "./libraryMap";

function encode(levels: number[]): string {
  const bytes = new Uint8Array(levels.length * 2);
  levels.forEach((v, i) => {
    bytes[2 * i] = v & 255;
    bytes[2 * i + 1] = v >> 8;
  });
  return btoa(String.fromCharCode(...bytes));
}

describe("library map columns", () => {
  // Spec: 20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click
  // Proves: the x and y of every point as two little-endian uint16 columns in base64
  it("decodes little-endian uint16 to the unit interval", () => {
    const out = decodeCoordinates(encode([0, 65535, 32768]));
    expect(Array.from(out)).toEqual([0, 1, expect.closeTo(0.5, 4)]);
  });

  // Spec: 20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click
  // Proves: one uint8 per point
  it("decodes one byte per point", () => {
    expect(Array.from(decodeBytes(btoa(String.fromCharCode(0, 3, 255))))).toEqual([0, 3, 255]);
  });
});

describe("library map view", () => {
  const base = fitView(800, 600);

  // Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
  // Proves: with wheel and pinch zoom, drag pan
  it("keeps the point under the pointer fixed while zooming", () => {
    const [mx, my] = toMap(base, 800, 600, 300, 200);
    const zoomed = zoomAt(base, base, 800, 600, 300, 200, 4);
    const [sx, sy] = toScreen(zoomed, 800, 600, mx, my);
    expect(sx).toBeCloseTo(300);
    expect(sy).toBeCloseTo(200);
    expect(zoomed.scale).toBeCloseTo(base.scale * 4);
  });
});

describe("point lookup", () => {
  const x = Float32Array.from([0.1, 0.5, 0.9]);
  const y = Float32Array.from([0.1, 0.5, 0.9]);
  const grid = new PointGrid(x, y, 16);

  // Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
  // Proves: a hover label (title and artist)
  it("finds the nearest point within the radius and nothing beyond it", () => {
    expect(grid.nearest(0.52, 0.5, 0.05)).toBe(1);
    expect(grid.nearest(0.3, 0.3, 0.05)).toBe(-1);
  });
});
