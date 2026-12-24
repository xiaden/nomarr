/**
 * Drawing the library map on a canvas, shared by Explore's map and Home's live map. One call draws every point at
 * once (no element per song), and callers draw again only when something changed.
 */
import { type View, toMap, toScreen } from "./libraryMap";
import type { Box, Position } from "./mapPick";

/** Dot size in CSS pixels: small when the whole library is in view, larger as you zoom in. */
export function dotSize(zoom: number): number {
  return Math.min(7, 2 + Math.log2(Math.max(1, zoom)) * 0.7);
}

/** Size the canvas's pixel buffer to its CSS size; reallocating it only when the size or pixel ratio changed. */
export function sizeCanvas(canvas: HTMLCanvasElement, width: number, height: number): CanvasRenderingContext2D | null {
  const context = canvas.getContext("2d");
  if (!context) return null;
  const ratio = window.devicePixelRatio || 1;
  const w = Math.round(width * ratio);
  const h = Math.round(height * ratio);
  if (canvas.width !== w) canvas.width = w;
  if (canvas.height !== h) canvas.height = h;
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  return context;
}

export interface PointsLayer {
  x: Float32Array;
  y: Float32Array;
  view: View;
  /** The view that shows the whole map; dots grow as the view zooms in from it. */
  base: View;
  width: number;
  height: number;
  /** Colour code per point: an index into `palette`, or 100 + n for the accent at tier n's strength. All 0 when absent. */
  colourOf?: Uint8Array;
  /** 1 for a point drawn faint in the background. */
  dimmed?: Uint8Array;
  palette: readonly string[];
  accent: string;
  /** The colour for a code the palette does not have. */
  fallback: string;
  /** Opacity of each tier of mood colouring, indexed by tier. */
  tierAlpha: readonly number[];
  /** Points from this index on are drawn bigger, in `highlight`: the songs that just arrived. */
  highlightFrom?: number;
  highlight?: string;
}

/** Every point, faint ones first so the bright ones lie on top of them. */
export function drawPoints(context: CanvasRenderingContext2D, layer: PointsLayer): void {
  const { x, y, view, base, width, height, colourOf, dimmed, palette } = layer;
  const side = dotSize(view.scale / base.scale);
  const [x0, y0] = toMap(view, width, height, -side, -side);
  const [x1, y1] = toMap(view, width, height, width + side, height + side);
  const from = layer.highlightFrom ?? x.length;
  const pass = (back: boolean) => {
    const groups = new Map<number, number[]>();
    for (let i = 0; i < from; i++) {
      const px = x[i]!;
      const py = y[i]!;
      if (px < x0 || px > x1 || py < y0 || py > y1) continue;
      if ((dimmed?.[i] === 1) !== back) continue;
      const key = colourOf?.[i] ?? 0;
      const list = groups.get(key);
      if (list) list.push(i);
      else groups.set(key, [i]);
    }
    for (const [key, list] of groups) {
      context.globalAlpha = back ? 0.16 : key >= 100 ? (layer.tierAlpha[key - 100] ?? 1) : 0.85;
      context.fillStyle = key >= 100 ? layer.accent : (palette[key] ?? layer.fallback);
      for (const i of list) {
        const [sx, sy] = toScreen(view, width, height, x[i]!, y[i]!);
        context.fillRect(sx - side / 2, sy - side / 2, side, side);
      }
    }
  };
  pass(true);
  pass(false);
  if (layer.highlightFrom !== undefined && layer.highlight) {
    context.globalAlpha = 1;
    context.fillStyle = layer.highlight;
    const big = side * 1.9;
    for (let i = layer.highlightFrom; i < x.length; i++) {
      const [sx, sy] = toScreen(view, width, height, x[i]!, y[i]!);
      if (sx < -big || sy < -big || sx > width + big || sy > height + big) continue;
      context.fillRect(sx - big / 2, sy - big / 2, big, big);
    }
  }
  context.globalAlpha = 1;
}

export interface OverlayLayer {
  view: View;
  width: number;
  height: number;
  colour: string;
  /** Drawn a little wider underneath, so the marks stand out from dots of any colour. */
  casing: string;
  /** A ring round the picked point (map position). */
  ring?: Position;
  area?: Box;
  line?: { from: Position; to?: Position };
  /** The keyboard's crosshair (map position). */
  cursor?: Position;
}

/** What the person is doing on top of the map: a ring, a box, a line, the keyboard cursor. Cheap, so it redraws as they drag. */
export function drawOverlay(context: CanvasRenderingContext2D, layer: OverlayLayer): void {
  drawMarks(context, layer, layer.casing, 2);
  drawMarks(context, layer, layer.colour, 0);
}

/** Every mark once in *colour*, *extra* pixels wider on each side. */
function drawMarks(context: CanvasRenderingContext2D, layer: OverlayLayer, colour: string, extra: number): void {
  const { view, width, height } = layer;
  const at = (p: Position) => toScreen(view, width, height, p[0], p[1]);
  context.strokeStyle = colour;
  context.fillStyle = colour;
  context.lineWidth = 2.5 + 2 * extra;
  if (layer.ring) {
    const [sx, sy] = at(layer.ring);
    context.beginPath();
    context.arc(sx, sy, 9, 0, Math.PI * 2);
    context.stroke();
  }
  if (layer.area) {
    const [x0, y0] = at([layer.area.left, layer.area.top]);
    const [x1, y1] = at([layer.area.right, layer.area.bottom]);
    if (!extra) context.setLineDash([6, 4]);
    context.strokeRect(x0, y0, x1 - x0, y1 - y0);
    context.setLineDash([]);
  }
  if (layer.line) {
    const from = at(layer.line.from);
    const to = layer.line.to ? at(layer.line.to) : undefined;
    if (to) {
      context.beginPath();
      context.moveTo(from[0], from[1]);
      context.lineTo(to[0], to[1]);
      context.stroke();
    }
    for (const end of to ? [from, to] : [from]) {
      context.beginPath();
      context.arc(end[0], end[1], 7 + extra, 0, Math.PI * 2);
      context.fill();
    }
  }
  if (layer.cursor) {
    const [sx, sy] = at(layer.cursor);
    context.lineWidth = 1.5 + 2 * extra;
    context.beginPath();
    context.moveTo(sx - 12, sy);
    context.lineTo(sx + 12, sy);
    context.moveTo(sx, sy - 12);
    context.lineTo(sx, sy + 12);
    context.stroke();
  }
}
