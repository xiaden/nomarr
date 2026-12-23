/**
 * Pure helpers of the Library map: decoding the compact columns, the view (zoom and pan) and finding the
 * point under the pointer. The canvas component only draws what these compute.
 */

const LEVELS = 65535;

/** A base64 column of little-endian uint16 as unit-interval floats. */
export function decodeCoordinates(encoded: string): Float32Array {
  const raw = atob(encoded);
  const out = new Float32Array(raw.length >> 1);
  for (let i = 0; i < out.length; i++) out[i] = (raw.charCodeAt(2 * i) | (raw.charCodeAt(2 * i + 1) << 8)) / LEVELS;
  return out;
}

/** A base64 column of uint8 (colour codes or tiers). */
export function decodeBytes(encoded: string): Uint8Array {
  const raw = atob(encoded);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < out.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** What part of the unit-square map is on screen: its centre and how many pixels one map unit spans. */
export interface View {
  cx: number;
  cy: number;
  /** Pixels per map unit. */
  scale: number;
}

export const MAX_ZOOM = 400;

/** The view that fits the whole map in a canvas of `width` x `height` pixels, with a small margin. */
export function fitView(width: number, height: number, margin = 12): View {
  const side = Math.max(1, Math.min(width, height) - 2 * margin);
  return { cx: 0.5, cy: 0.5, scale: side };
}

export function toScreen(view: View, width: number, height: number, x: number, y: number): [number, number] {
  return [(x - view.cx) * view.scale + width / 2, (y - view.cy) * view.scale + height / 2];
}

export function toMap(view: View, width: number, height: number, sx: number, sy: number): [number, number] {
  return [(sx - width / 2) / view.scale + view.cx, (sy - height / 2) / view.scale + view.cy];
}

/** Zoom by `factor` keeping the map point under the screen point (`sx`, `sy`) where it is; zoom stays within bounds. */
export function zoomAt(
  view: View,
  base: View,
  width: number,
  height: number,
  sx: number,
  sy: number,
  factor: number,
): View {
  const scale = Math.min(base.scale * MAX_ZOOM, Math.max(base.scale, view.scale * factor));
  const [mx, my] = toMap(view, width, height, sx, sy);
  return clampView({ cx: mx - (sx - width / 2) / scale, cy: my - (sy - height / 2) / scale, scale }, base);
}

/** Pan by a screen distance. */
export function panBy(view: View, base: View, dx: number, dy: number): View {
  return clampView({ ...view, cx: view.cx - dx / view.scale, cy: view.cy - dy / view.scale }, base);
}

/** Keep the centre inside the map, so it cannot be dragged out of sight. */
export function clampView(view: View, base: View): View {
  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  return { cx: clamp(view.cx), cy: clamp(view.cy), scale: Math.max(base.scale, view.scale) };
}

/** A grid over the unit square holding point indices, so the point under the pointer is found without scanning all. */
export class PointGrid {
  private readonly cells: Int32Array;
  private readonly starts: Int32Array;
  readonly size: number;

  constructor(
    private readonly x: Float32Array,
    private readonly y: Float32Array,
    size = 128,
  ) {
    this.size = size;
    const count = x.length;
    const cellOf = (i: number) => this.cell(x[i]!, y[i]!);
    const tally = new Int32Array(size * size + 1);
    for (let i = 0; i < count; i++) tally[cellOf(i) + 1]!++;
    for (let c = 0; c < size * size; c++) tally[c + 1]! += tally[c]!;
    this.starts = tally;
    this.cells = new Int32Array(count);
    const fill = tally.slice(0, size * size);
    for (let i = 0; i < count; i++) this.cells[fill[cellOf(i)]!++] = i;
  }

  private cell(x: number, y: number): number {
    const at = (v: number) => Math.min(this.size - 1, Math.max(0, Math.floor(v * this.size)));
    return at(y) * this.size + at(x);
  }

  /** The point nearest to map position (`mx`, `my`) within `radius` map units, or -1. `skip` rejects points. */
  nearest(mx: number, my: number, radius: number, skip?: (index: number) => boolean): number {
    const span = Math.ceil(radius * this.size);
    const gx = Math.floor(mx * this.size);
    const gy = Math.floor(my * this.size);
    let best = -1;
    let bestDistance = radius * radius;
    for (let cy = Math.max(0, gy - span); cy <= Math.min(this.size - 1, gy + span); cy++) {
      for (let cx = Math.max(0, gx - span); cx <= Math.min(this.size - 1, gx + span); cx++) {
        const c = cy * this.size + cx;
        for (let k = this.starts[c]!; k < this.starts[c + 1]!; k++) {
          const i = this.cells[k]!;
          if (skip?.(i)) continue;
          const dx = this.x[i]! - mx;
          const dy = this.y[i]! - my;
          const d = dx * dx + dy * dy;
          if (d <= bestDistance) {
            best = i;
            bestDistance = d;
          }
        }
      }
    }
    return best;
  }
}

/** Distinguishable hues for genre families (the list is in the family order the server sends); `Other` is muted. */
export const FAMILY_COLOURS = [
  "#e2a656",
  "#7cc0ae",
  "#ee7f64",
  "#7aa7e8",
  "#c58ae0",
  "#a8d070",
  "#e87aa6",
  "#58c4d8",
  "#d9c84f",
  "#9a8cf0",
  "#e08a4a",
  "#6fbf8a",
  "#d46f6f",
  "#7ec8e3",
  "#b5a042",
  "#a3a3b8",
] as const;

/** Mood tiers (0 none .. 3 strict) as opacity of the accent colour. */
export const TIER_ALPHA = [0.14, 0.4, 0.7, 1] as const;
