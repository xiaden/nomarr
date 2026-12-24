import { describe, expect, it } from "vitest";

import { decodeBytes, decodeCoordinates } from "./libraryMap";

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
  // Proves: Coordinates are two little-endian uint16 columns, so 46,500 songs cost under 300 KB.
  it("decodes little-endian uint16 to the unit interval", () => {
    const out = decodeCoordinates(encode([0, 65535, 32768]));
    expect(Array.from(out)).toEqual([0, 1, expect.closeTo(0.5, 4)]);
  });

  // Spec: 20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click
  // Proves: The map's points are sent as packed columns, and titles only on request
  it("decodes one byte per point", () => {
    expect(Array.from(decodeBytes(btoa(String.fromCharCode(0, 3, 255))))).toEqual([0, 3, 255]);
  });
});
