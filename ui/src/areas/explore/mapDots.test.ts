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

  // Spec: 20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-
  // Proves: The more pronounced the mood, the more solid the dot.
  it("is more solid the more pronounced the mood", () => {
    const looks = dotLooks({ ...style, strength: Uint8Array.from([255, 128, 0]) });
    expect(look(looks, 0).alpha).toBeGreaterThan(look(looks, 1).alpha);
    expect(look(looks, 1).alpha).toBeGreaterThan(look(looks, 2).alpha);
  });

  // Spec: 20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-
  // Proves: Picking a mood or a family in the legend fades every other dot, which keeps its colour.
  it("fades every dot outside the mood singled out, and keeps its colour", () => {
    const strength = Uint8Array.from([0, 255, 255]);
    const looks = dotLooks({ ...style, strength, faded: Uint8Array.from([0, 1, 1]) });
    // Even the faintest song of the chosen mood stands well clear of the strongest of another.
    expect(look(looks, 0).alpha).toBeGreaterThan(5 * look(looks, 1).alpha);
    expect(look(looks, 1).colour).toEqual([0, 0, 255]);
  });
});

describe("a song that just arrived", () => {
  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: Songs that arrived since the last read are drawn as new dots
  it("is drawn after all others, bigger and in its own colour", () => {
    const fresh = Uint8Array.from([0, 1, 0]);
    expect(drawOrder(3, fresh).at(-1)).toBe(1);
    const looks = dotLooks({ ...style, fresh, freshColour: "#ffffff" });
    expect(look(looks, 1).colour).toEqual([255, 255, 255]);
    expect(look(looks, 1).size).toBeGreaterThan(look(looks, 0).size);
  });
});

describe("the order dots are drawn in", () => {
  // Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
  // Proves: in a mixed order so that no colour always lies on top
  it("has every dot once, is mixed, and is the same every time", () => {
    const order = drawOrder(1000);
    const inOrder = Array.from({ length: 1000 }, (_, i) => i);
    expect([...order].sort((a, b) => a - b)).toEqual(inOrder);
    expect([...order]).not.toEqual(inOrder);
    expect(drawOrder(1000)).toEqual(order);
    // Mixed all through: the first half of the list is not still mostly in front.
    const early = [...order.slice(0, 500)].filter((i) => i < 500).length;
    expect(Math.abs(early - 250)).toBeLessThan(60);
  });
});
