import { describe, expect, it } from "vitest";

import { clampWeight } from "./songMix";

describe("clampWeight", () => {
  // Spec: 20261223-055921-a-song-path-or-alchemy-mix-is-refused-when-its-songs-backbone-or-length-
  // Proves: when a weight is outside its range
  it("keeps a typed weight inside the range the API takes and falls back to 1", () => {
    expect(clampWeight("3.5")).toBe(3.5);
    expect(clampWeight("0")).toBe(0.1);
    expect(clampWeight("99")).toBe(10);
    expect(clampWeight("")).toBe(1);
    expect(clampWeight("abc")).toBe(1);
  });
});
