import { describe, expect, it } from "vitest";

import { PointGrid } from "./libraryMap";
import { alongLine, boxOf, chunk, linePositions, pickAlongLine, pointsInBox, spreadPick } from "./mapPick";

// A 10 x 10 lattice of points over the unit square, so every expectation can be counted by hand.
const lattice = (() => {
  const x: number[] = [];
  const y: number[] = [];
  for (let row = 0; row < 10; row++)
    for (let col = 0; col < 10; col++) {
      x.push((col + 0.5) / 10);
      y.push((row + 0.5) / 10);
    }
  return { x: Float32Array.from(x), y: Float32Array.from(y) };
})();

// Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
describe("area on the map", () => {
  it("finds the points inside a box dragged from any corner", () => {
    const box = boxOf([0.4, 0.4], [0.0, 0.0]);
    expect(box).toEqual({ left: 0, top: 0, right: 0.4, bottom: 0.4 });
    const inside = pointsInBox(lattice.x, lattice.y, box);
    expect(inside).toHaveLength(16);
    expect(inside.every((i) => lattice.x[i]! <= 0.4 && lattice.y[i]! <= 0.4)).toBe(true);
  });

  it("finds nothing in an empty box", () => {
    expect(pointsInBox(lattice.x, lattice.y, boxOf([0.01, 0.01], [0.02, 0.02]))).toEqual([]);
  });
});

// Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
describe("spreading a pick", () => {
  it("takes evenly spaced songs from a longer list", () => {
    expect(spreadPick([0, 1, 2, 3, 4, 5, 6, 7, 8, 9], 5)).toEqual([0, 2, 4, 6, 8]);
  });

  it("takes everything when the area holds no more than was asked for", () => {
    expect(spreadPick([4, 5], 25)).toEqual([4, 5]);
    expect(spreadPick([4, 5], 0)).toEqual([]);
  });

  it("never repeats a song", () => {
    const picked = spreadPick(
      Array.from({ length: 739 }, (_, i) => i),
      25,
    );
    expect(new Set(picked).size).toBe(25);
  });
});

// Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
describe("line on the map", () => {
  const grid = new PointGrid(lattice.x, lattice.y, 16);

  it("spaces its places evenly with both ends on the line", () => {
    const places = linePositions([0, 0], [1, 0], 5);
    expect(places.map((p) => p[0])).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(linePositions([0, 0], [1, 1], 1)).toEqual([[0.5, 0.5]]);
  });

  it("lists songs in order from the start to the end of the line", () => {
    const picked = pickAlongLine(grid, lattice.x, lattice.y, [0.05, 0.55], [0.95, 0.55], 10);
    expect(picked).toHaveLength(10);
    const along = picked.map((i) => alongLine([0.05, 0.55], [0.95, 0.55], [lattice.x[i]!, lattice.y[i]!]));
    expect(along).toEqual([...along].sort((p, q) => p - q));
    expect(along[0]).toBeLessThan(0.1);
    expect(along.at(-1)).toBeGreaterThan(0.9);
  });

  it("takes no song twice, even when the line asks for more places than a short stretch has songs", () => {
    const picked = pickAlongLine(grid, lattice.x, lattice.y, [0.5, 0.5], [0.52, 0.5], 12);
    expect(new Set(picked).size).toBe(picked.length);
    expect(picked).toHaveLength(12);
  });

  it("comes back with fewer songs only when the map has fewer points", () => {
    const few = Float32Array.from([0.2, 0.8]);
    const picked = pickAlongLine(new PointGrid(few, few, 16), few, few, [0, 0], [1, 1], 25);
    expect(picked).toEqual([0, 1]);
  });
});

// Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
describe("batches", () => {
  it("cuts a list into pieces of at most the size", () => {
    expect(chunk([1, 2, 3, 4, 5], 2)).toEqual([[1, 2], [3, 4], [5]]);
    expect(chunk([], 200)).toEqual([]);
  });
});
