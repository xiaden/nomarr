import { describe, expect, it } from "vitest";

import { LOOK_WIDTH, dotLooks, dotRoom, drawOrder } from "./mapDots";

const style = { codes: Uint8Array.from([0, 1, 255]), palette: ["#ff0000", "#0000ff"], other: "#808080", light: false };
type Look = { colour: number[]; alpha: number; size: number };
const look = (looks: Float32Array, i: number): Look => {
  const [red, green, blue, alpha, size] = looks.subarray(i * LOOK_WIDTH, (i + 1) * LOOK_WIDTH);
  return { colour: [red, green, blue].map((v) => Math.round(v! * 255)), alpha: alpha!, size: size! };
};

// Spec: 20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-
describe("how a dot of the map looks", () => {
  it("takes the colour of its mood, and the plain one when it has none", () => {
    const looks = dotLooks(style);
    expect([0, 1, 2].map((i) => look(looks, i).colour)).toEqual([
      [255, 0, 0],
      [0, 0, 255],
      [128, 128, 128],
    ]);
  });

  it("is more solid the more pronounced the mood", () => {
    const looks = dotLooks({ ...style, strength: Uint8Array.from([255, 128, 0]) });
    expect(look(looks, 0).alpha).toBeGreaterThan(look(looks, 1).alpha);
    expect(look(looks, 1).alpha).toBeGreaterThan(look(looks, 2).alpha);
  });

  it("fades every dot outside the mood singled out, and keeps its colour", () => {
    const strength = Uint8Array.from([0, 255, 255]);
    const looks = dotLooks({ ...style, strength, faded: Uint8Array.from([0, 1, 1]) });
    // Even the faintest song of the chosen mood stands well clear of the strongest of another.
    expect(look(looks, 0).alpha).toBeGreaterThan(5 * look(looks, 1).alpha);
    expect(look(looks, 1).colour).toEqual([0, 0, 255]);
  });

  it("is bigger and more solid in a small library, and at its base size in a large one", () => {
    const library = (songs: number) =>
      look(dotLooks({ ...style, codes: new Uint8Array(songs), strength: new Uint8Array(songs).fill(100) }), 0);
    const [small, medium, large, huge] = [130, 5_000, 20_000, 46_000].map(library) as [Look, Look, Look, Look];
    expect(small.size).toBeGreaterThan(medium.size);
    expect(medium.size).toBeGreaterThan(large.size);
    expect(small.alpha).toBeGreaterThan(large.alpha);
    expect(huge).toEqual(large);
    expect(dotRoom(20_000)).toBe(1);
  });
});

// Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
describe("a song that just arrived", () => {
  it("is drawn after all others, bigger and in its own colour", () => {
    const fresh = Uint8Array.from([0, 1, 0]);
    expect(drawOrder(3, fresh).at(-1)).toBe(1);
    const looks = dotLooks({ ...style, fresh, freshColour: "#ffffff" });
    expect(look(looks, 1).colour).toEqual([255, 255, 255]);
    expect(look(looks, 1).size).toBeGreaterThan(look(looks, 0).size);
  });
});

// Spec: 20261223-055500-the-library-map-screen-draws-on-a-canvas-and-discloses-its-layers-map-pl
describe("the order dots are drawn in", () => {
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
