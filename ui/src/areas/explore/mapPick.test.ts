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

describe("area on the map", () => {
  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: gets the songs whose dots lie inside, whichever corner the drag began from
  it("finds the points inside a box dragged from any corner", () => {
    const box = boxOf([0.4, 0.4], [0.0, 0.0]);
    expect(box).toEqual({ left: 0, top: 0, right: 0.4, bottom: 0.4 });
    const inside = pointsInBox(lattice.x, lattice.y, box);
    expect(inside).toHaveLength(16);
    expect(inside.every((i) => lattice.x[i]! <= 0.4 && lattice.y[i]! <= 0.4)).toBe(true);
  });
});

describe("spreading a pick", () => {
  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: A list from an area is spread evenly over everything the box holds
  it("takes evenly spaced songs from a longer list", () => {
    expect(spreadPick([0, 1, 2, 3, 4, 5, 6, 7, 8, 9], 5)).toEqual([0, 2, 4, 6, 8]);
  });

  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: no list holds a song twice
  it("never repeats a song", () => {
    const picked = spreadPick(
      Array.from({ length: 739 }, (_, i) => i),
      25,
    );
    expect(new Set(picked).size).toBe(25);
  });
});

describe("line on the map", () => {
  const grid = new PointGrid(lattice.x, lattice.y, 16);

  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: In Line they give a start and an end and get songs from one to the other in even steps.
  it("spaces its places evenly with both ends on the line", () => {
    const places = linePositions([0, 0], [1, 0], 5);
    expect(places.map((p) => p[0])).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(linePositions([0, 0], [1, 1], 1)).toEqual([[0.5, 0.5]]);
  });

  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: get songs from one to the other in even steps
  it("lists songs in order from the start to the end of the line", () => {
    const picked = pickAlongLine(grid, lattice.x, lattice.y, [0.05, 0.55], [0.95, 0.55], 10);
    expect(picked).toHaveLength(10);
    const along = picked.map((i) => alongLine([0.05, 0.55], [0.95, 0.55], [lattice.x[i]!, lattice.y[i]!]));
    expect(along).toEqual([...along].sort((p, q) => p - q));
    expect(along[0]).toBeLessThan(0.1);
    expect(along.at(-1)).toBeGreaterThan(0.9);
  });
});

describe("batches", () => {
  // Spec: 20261223-224409-a-playlist-can-be-made-from-a-box-or-a-line-drawn-on-the-library-map
  // Proves: titles are asked for in batches of at most 200
  it("cuts a list into pieces of at most the size", () => {
    expect(chunk([1, 2, 3, 4, 5], 2)).toEqual([[1, 2], [3, 4], [5]]);
    expect(chunk([], 200)).toEqual([]);
  });
});
