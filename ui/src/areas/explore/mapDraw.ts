/** Drawing what the person does on top of the library map; the dots themselves are `mapPaint.ts`. */
import { type View, toScreen } from "./libraryMap";
import { fitBuffer } from "./mapPaint";
import type { Box, Position } from "./mapPick";

/** The canvas's context, cleared and scaled to CSS pixels. */
export function sizeCanvas(canvas: HTMLCanvasElement, width: number, height: number): CanvasRenderingContext2D | null {
  const context = canvas.getContext("2d");
  if (!context) return null;
  const ratio = fitBuffer(canvas, width, height);
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.clearRect(0, 0, width, height);
  return context;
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
