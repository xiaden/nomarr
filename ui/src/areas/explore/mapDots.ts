/** How each dot of the library map looks: its colour, how solid it is and how big. Where it goes is the painter's. */
import { token } from "@/lib/cn";

/** Dot size in CSS pixels against the whole-map view: 1 there, up to 3.5 times bigger as you zoom in. */
export function dotGrowth(zoom: number): number {
  return Math.min(3.5, 1 + Math.log2(Math.max(1, zoom)) * 0.35);
}

/** From this many songs on, dots have their base size; the sizes below were chosen on a library of 46,000. */
const FULL_AT_SONGS = 20_000;
const MAX_ROOM = 4;

/** How much bigger dots may be in a small library, so that a hundred songs are not a hundred specks. */
export function dotRoom(songs: number): number {
  return Math.min(MAX_ROOM, Math.max(1, Math.sqrt(FULL_AT_SONGS / Math.max(1, songs))));
}

/** Zooming in by this factor makes every dot as solid as the strongest: there is room to see each one by then. */
const SOLID_AT_ZOOM = 64;
/** Strength of a dot whose colouring has none, such as a genre family. */
const PLAIN_STRENGTH = 200;
/** Numbers per dot in the array `dotLooks` returns: red, green, blue, opacity (0 to 1) and size in CSS pixels. */
export const LOOK_WIDTH = 5;

export interface DotStyle {
  /** Colour per dot as an index into `palette`; an index it does not have gets `other`. */
  codes: Uint8Array;
  palette: readonly string[];
  other: string;
  /** 0 (barely) to 255 (the most) per dot; dots are plain without it. */
  strength?: Uint8Array;
  /** 1 for each dot that stands back so that the others stand out; absent when nothing is singled out. */
  faded?: Uint8Array;
  /** 1 for each song that just arrived: big and solid, in `freshColour`. */
  fresh?: Uint8Array;
  freshColour?: string;
  light: boolean;
  /** How far the view is zoomed in from the whole map. */
  zoom?: number;
}

const rgb = (hex: string) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) || 0) / 255);
const mix = (from: number, to: number, share: number) => from + (to - from) * share;

/** Every dot's look, `LOOK_WIDTH` numbers each. A stronger mood is more solid and a little bigger. */
export function dotLooks(style: DotStyle): Float32Array {
  const { codes, strength, faded, fresh, zoom = 1 } = style;
  const palette = style.palette.map(rgb);
  const other = rgb(style.other);
  const freshColour = rgb(style.freshColour ?? style.other);
  const room = dotRoom(codes.length);
  const growth = Math.max(room, dotGrowth(zoom));
  const solid = Math.min(
    1,
    Math.max(Math.log2(Math.max(1, zoom)) / Math.log2(SOLID_AT_ZOOM), (0.6 * (room - 1)) / (MAX_ROOM - 1)),
  );
  // On a light page the same opacity reads fainter.
  const gain = style.light ? 1.15 : 1;
  const out = new Float32Array(codes.length * LOOK_WIDTH);
  for (let i = 0; i < codes.length; i++) {
    const s = mix((strength?.[i] ?? PLAIN_STRENGTH) / 255, 1, solid);
    let colour = palette[codes[i]!] ?? other;
    let alpha = mix(0.18, 0.8, s * s);
    let size = mix(1.1, 1.7, s);
    if (faded) {
      alpha = faded[i] ? 0.07 : mix(0.4, 0.95, s);
      size = faded[i] ? 1.1 : mix(1.3, 1.9, s);
    }
    if (fresh?.[i]) {
      colour = freshColour;
      alpha = 1;
      size = 3.6 / Math.sqrt(growth);
    }
    out.set([colour[0]!, colour[1]!, colour[2]!, Math.min(1, alpha * gain), size * growth], i * LOOK_WIDTH);
  }
  return out;
}

/**
 * The order dots are drawn in: mixed, so that no colour always lies on top of another, and the same every time.
 * Dots marked in `last` come after all others.
 */
export function drawOrder(count: number, last?: Uint8Array): Uint32Array {
  const order = Uint32Array.from({ length: count }, (_, i) => i);
  let state = 1;
  for (let i = count - 1; i > 0; i--) {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    const j = Math.floor((state / 2 ** 32) * (i + 1));
    [order[i], order[j]] = [order[j]!, order[i]!];
  }
  return last ? Uint32Array.from([...order.filter((i) => !last[i]), ...order.filter((i) => last[i])]) : order;
}

/** The theme's colour for a mood, by the name the server gives it ("Party-like" is `--mood-party-like`). */
export const moodColour = (name: string): string => token(`mood-${name.toLowerCase()}`);
