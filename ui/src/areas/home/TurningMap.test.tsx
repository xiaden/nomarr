import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TURN_MS, TurningMap } from "./TurningMap";
import { type Rotation, followedBy } from "./rotation";

/** Every rotation the map was drawn at. */
let drawn: Rotation[] = [];
let turns = true;
vi.mock("@/areas/explore/mapPaint", () => ({
  createPainter: () => ({
    turns,
    load: () => undefined,
    flat: () => undefined,
    turned: (rotation: Rotation) => drawn.push(rotation),
    dispose: () => undefined,
  }),
}));

let frames: ((now: number) => void)[] = [];
/** Let the browser draw `count` frames, `gap` ms apart. */
let clock = 0;
const run = (count: number, gap: number) =>
  act(() => {
    for (let i = 0; i < count; i++) {
      const due = frames;
      frames = [];
      clock += gap;
      due.forEach((frame) => frame(clock));
    }
  });

beforeEach(() => {
  drawn = [];
  turns = true;
  frames = [];
  vi.stubGlobal("requestAnimationFrame", (frame: (now: number) => void) => frames.push(frame));
  vi.stubGlobal("cancelAnimationFrame", () => (frames = []));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const places = { x: new Float32Array(1), y: new Float32Array(1), z: new Float32Array(1) };
const looks = new Float32Array(5);
const order = new Uint32Array(1);
/** Where the point of the ball nearest the viewer goes between two drawings: right, down, towards the viewer. */
const nearestGoes = (from: Rotation, to: Rotation) => {
  const undone = [0, 3, 6, 1, 4, 7, 2, 5, 8].map((i) => from[i]!);
  return followedBy(undone, to).slice(6);
};
const mount = () =>
  render(<TurningMap places={places} looks={looks} order={order} width={400} height={300} label="Map of 1 songs" />);

describe("the turning map", () => {
  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: turning to the right once every 30 seconds
  it("makes one turn in 30 seconds however many frames that takes", () => {
    expect(TURN_MS).toBe(30_000);
    mount();
    run(1, 0);
    const start = drawn.at(-1)!;
    run(15 * 25, 40);
    expect(Math.max(...start.map((value, i) => Math.abs(value - drawn.at(-1)![i]!)))).toBeGreaterThan(1);
    run(15 * 25, 40);
    start.forEach((value, i) => expect(drawn.at(-1)![i]).toBeCloseTo(value, 6));
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: so it goes on turning to the right however it was dragged
  it.each([
    [0, 0],
    [0, 200],
    [0, -200],
    [150, 390],
    [-300, 700],
  ])("turns to the right after being dragged by %i, %i", (x, y) => {
    mount();
    run(1, 0);
    const map = screen.getByRole("img");
    map.setPointerCapture = () => undefined;
    fireEvent.pointerDown(map, { clientX: 0, clientY: 0 });
    fireEvent.pointerMove(map, { clientX: x, clientY: y });
    fireEvent.pointerUp(map);
    const before = drawn.at(-1)!;
    run(1, 40);
    const [right, down] = nearestGoes(before, drawn.at(-1)!);
    expect(right).toBeGreaterThan(0.005);
    expect(Math.abs(down!)).toBeLessThan(0.0001);
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: the side facing the viewer follows the pointer
  it("follows the pointer in both directions", () => {
    mount();
    const map = screen.getByRole("img");
    map.setPointerCapture = () => undefined;
    fireEvent.pointerDown(map, { clientX: 0, clientY: 0 });
    let before = drawn.at(-1)!;
    fireEvent.pointerMove(map, { clientX: 10, clientY: 0 });
    expect(nearestGoes(before, drawn.at(-1)!)[0]).toBeGreaterThan(0.05);
    before = drawn.at(-1)!;
    fireEvent.pointerMove(map, { clientX: 10, clientY: 10 });
    expect(nearestGoes(before, drawn.at(-1)!)[1]).toBeGreaterThan(0.05);
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: It can be dragged, stopped and started
  it("stops and starts at a button", () => {
    mount();
    run(3, 16);
    fireEvent.click(screen.getByRole("button", { name: "Stop turning" }));
    const count = drawn.length;
    run(3, 16);
    expect(drawn.length).toBe(count);
    fireEvent.click(screen.getByRole("button", { name: "Turn the map" }));
    run(3, 16);
    expect(drawn.length).toBeGreaterThan(count);
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: starts still for people who ask their system for less motion
  it("stands still from the start for people who asked for less motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    mount();
    run(3, 16);
    expect(new Set(drawn.map(String)).size).toBe(1);
    expect(screen.getByRole("button", { name: "Turn the map" })).toBeTruthy();
  });

  // Spec: 20261223-224409-the-live-map-on-home-shows-songs-as-they-arrive
  // Proves: a browser that cannot draw it turning shows it still
  it("offers no turning where the browser cannot draw it", () => {
    turns = false;
    mount();
    run(3, 16);
    expect(new Set(drawn.map(String)).size).toBe(1);
    expect(screen.queryByRole("button")).toBeNull();
  });
});
