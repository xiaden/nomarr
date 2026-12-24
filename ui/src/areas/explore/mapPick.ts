/**
 * Picking songs from the library map: the points inside a dragged box, and the points along a drawn line. Pure
 * functions over the map's own columns, so the browser needs only the points it already holds. Titles come later,
 * for the few points that are picked.
 */
import type { PointGrid } from "./libraryMap";

/** A place on the unit-square map. */
export type Position = readonly [number, number];

/** A box on the map, edges in map units. */
export interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** The box with these two corners, whichever way it was dragged. */
export function boxOf(a: Position, b: Position): Box {
  return {
    left: Math.min(a[0], b[0]),
    top: Math.min(a[1], b[1]),
    right: Math.max(a[0], b[0]),
    bottom: Math.max(a[1], b[1]),
  };
}

/** Indices of the points inside the box, in the map's own point order (which carries no meaning of its own). */
export function pointsInBox(x: Float32Array, y: Float32Array, box: Box): number[] {
  const out: number[] = [];
  for (let i = 0; i < x.length; i++) {
    const px = x[i]!;
    const py = y[i]!;
    if (px >= box.left && px <= box.right && py >= box.top && py <= box.bottom) out.push(i);
  }
  return out;
}

/** `count` of the indices, evenly spaced through the list; all of them when there are no more than `count`. */
export function spreadPick(indices: readonly number[], count: number): number[] {
  if (count <= 0) return [];
  if (indices.length <= count) return [...indices];
  const out: number[] = [];
  for (let k = 0; k < count; k++) out.push(indices[Math.floor((k * indices.length) / count)]!);
  return out;
}

/** `count` places spaced evenly along the line from `a` to `b`, both ends included. */
export function linePositions(a: Position, b: Position, count: number): Position[] {
  if (count <= 0) return [];
  if (count === 1) return [[(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]];
  return Array.from({ length: count }, (_, k) => {
    const t = k / (count - 1);
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] as const;
  });
}

/** How far along the line from `a` to `b` the point `p` projects: 0 at `a`, 1 at `b`. */
export function alongLine(a: Position, b: Position, p: Position): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const length = dx * dx + dy * dy;
  return length === 0 ? 0 : ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length;
}

/** The farthest two points of the unit square can be apart. */
const DIAGONAL = Math.SQRT2;

/**
 * The songs along a drawn line, in order from its start to its end: for each of `count` evenly spaced places on the
 * line, the nearest point not yet taken. A song is never taken twice, so a line through a thin part of the map
 * reaches further for its songs rather than repeating one. Fewer come back only when the map has fewer points.
 */
export function pickAlongLine(
  grid: PointGrid,
  x: Float32Array,
  y: Float32Array,
  a: Position,
  b: Position,
  count: number,
): number[] {
  const taken = new Set<number>();
  const skip = (index: number) => taken.has(index);
  for (const [px, py] of linePositions(a, b, Math.min(count, x.length))) {
    let found = -1;
    // A wider search only when the narrow one found nothing: most places have a point close by.
    for (let radius = 0.02; found < 0 && radius < DIAGONAL * 2; radius *= 2) {
      found = grid.nearest(px, py, radius, skip);
    }
    if (found >= 0) taken.add(found);
  }
  // Each place took the nearest free point, which can sit a little behind the place before it.
  return [...taken].sort((i, j) => alongLine(a, b, [x[i]!, y[i]!]) - alongLine(a, b, [x[j]!, y[j]!]));
}

/** The list cut into pieces of at most `size`. */
export function chunk<T>(items: readonly T[], size: number): T[][] {
  const out: T[][] = [];
  for (let at = 0; at < items.length; at += size) out.push(items.slice(at, at + size));
  return out;
}
