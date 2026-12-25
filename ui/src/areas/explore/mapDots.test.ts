import { describe, expect, it } from "vitest";

import { LOOK_WIDTH, dotLooks, drawOrder } from "./mapDots";

const style = { codes: Uint8Array.from([0, 1, 255]), palette: ["#ff0000", "#0000ff"], other: "#808080", light: false };
type Look = { colour: number[]; alpha: number; size: number };
const look = (looks: Float32Array, i: number): Look => {
  const [red, green, blue, alpha, size] = looks.subarray(i * LOOK_WIDTH, (i + 1) * LOOK_WIDTH);
  return { colour: [red, green, blue].map((v) => Math.round(v! * 255)), alpha: alpha!, size: size! };
};

describe("how a dot of the map looks", () => {
  // Spec: 20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-
  // Proves: A song with no mood score has no mood colour.
  it("takes the colour of its mood, and the plain one when it has none", () => {
    const looks = dotLooks(style);
    expect([0, 1, 2].map((i) => look(looks, i).colour)).toEqual([
      [255, 0, 0],
      [0, 0, 255],
      [128, 128, 128],
    ]);
  });
});

describe("a song that just arrived", () => {
  // Spec: 20261225-230801-new-songs-reach-the-home-map-without-moving-the-dots-already-there
  // Proves: Songs that arrived since the last read are drawn as new dots
  it("is drawn after all others, bigger and in its own colour", () => {
    const fresh = Uint8Array.from([0, 1, 0]);
    expect(drawOrder(3, fresh).at(-1)).toBe(1);
    const looks = dotLooks({ ...style, fresh, freshColour: "#ffffff" });
    expect(look(looks, 1).colour).toEqual([255, 255, 255]);
    expect(look(looks, 1).size).toBeGreaterThan(look(looks, 0).size);
  });
});
