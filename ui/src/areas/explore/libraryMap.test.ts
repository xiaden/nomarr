import { describe, expect, it } from "vitest";

import { PointGrid, decodeBytes, decodeCoordinates, fitView, panBy, toMap, toScreen, zoomAt } from "./libraryMap";

// Spec: 20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click
function encode(levels: number[]): string {
  const bytes = new Uint8Array(levels.length * 2);
  levels.forEach((v, i) => {
    bytes[2 * i] = v & 255;
    bytes[2 * i + 1] = v >> 8;
  });
  return btoa(String.fromCharCode(...bytes));
}

describe("library map columns", () => {
  it("decodes little-endian uint16 to the unit interval", () => {
    const out = decodeCoordinates(encode([0, 65535, 32768]));
    expect(Array.from(out)).toEqual([0, 1, expect.closeTo(0.5, 4)]);
  });

  it("decodes one byte per point", () => {
    expect(Array.from(decodeBytes(btoa(String.fromCharCode(0, 3, 255))))).toEqual([0, 3, 255]);
  });
});

// Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
describe("library map view", () => {
  const base = fitView(800, 600);

  it("round-trips screen and map positions", () => {
    const [sx, sy] = toScreen(base, 800, 600, 0.25, 0.75);
    const [mx, my] = toMap(base, 800, 600, sx, sy);
    expect(mx).toBeCloseTo(0.25);
    expect(my).toBeCloseTo(0.75);
  });

  it("keeps the point under the pointer fixed while zooming", () => {
    const [mx, my] = toMap(base, 800, 600, 300, 200);
    const zoomed = zoomAt(base, base, 800, 600, 300, 200, 4);
    const [sx, sy] = toScreen(zoomed, 800, 600, mx, my);
    expect(sx).toBeCloseTo(300);
    expect(sy).toBeCloseTo(200);
    expect(zoomed.scale).toBeCloseTo(base.scale * 4);
  });

  it("never zooms out past the whole map nor pans the centre out of it", () => {
    expect(zoomAt(base, base, 800, 600, 400, 300, 0.1).scale).toBe(base.scale);
    expect(panBy(base, base, -1e9, 1e9)).toMatchObject({ cx: 1, cy: 0 });
  });
});

// Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
describe("point lookup", () => {
  const x = Float32Array.from([0.1, 0.5, 0.9]);
  const y = Float32Array.from([0.1, 0.5, 0.9]);
  const grid = new PointGrid(x, y, 16);

  it("finds the nearest point within the radius and nothing beyond it", () => {
    expect(grid.nearest(0.52, 0.5, 0.05)).toBe(1);
    expect(grid.nearest(0.3, 0.3, 0.05)).toBe(-1);
  });

  it("can skip points, such as those the colouring dims", () => {
    expect(grid.nearest(0.5, 0.5, 0.05, (i) => i === 1)).toBe(-1);
  });
});
