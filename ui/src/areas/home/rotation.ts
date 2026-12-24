/**
 * Rotations of the map in space, as 3 by 3 matrices in WebGL's column order. x runs right, y runs down the screen and
 * z towards the viewer.
 */
export type Rotation = readonly number[];

/** Carries the side facing the viewer to the right. */
export function rightwards(radians: number): Rotation {
  const s = Math.sin(radians);
  const c = Math.cos(radians);
  return [c, 0, -s, 0, 1, 0, s, 0, c];
}

/** Carries the side facing the viewer down. */
export function downwards(radians: number): Rotation {
  const s = Math.sin(radians);
  const c = Math.cos(radians);
  return [1, 0, 0, 0, c, -s, 0, s, c];
}

/** The rotation `first` followed by `next`. */
export function followedBy(first: Rotation, next: Rotation): Rotation {
  return Array.from({ length: 9 }, (_, i) => {
    const row = i % 3;
    const column = i - row;
    return next[row]! * first[column]! + next[row + 3]! * first[column + 1]! + next[row + 6]! * first[column + 2]!;
  });
}
