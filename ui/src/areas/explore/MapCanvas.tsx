import { Minus, Plus, Scan } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { MAP_KEYS } from "@/copy/explore";
import { token } from "@/lib/cn";
import { useThemeVersion } from "@/lib/theme";
import { IconButton } from "@/ui/Button";

import { PointGrid, type View, fitView, panBy, toMap, zoomAt } from "./libraryMap";
import { type DotStyle, dotLooks, drawOrder } from "./mapDots";
import { drawOverlay, sizeCanvas } from "./mapDraw";
import { type Box, type Position, boxOf } from "./mapPick";
import { usePainter } from "./usePainter";

/** Zoom per wheel delta unit: exp(-delta * rate). */
const WHEEL_ZOOM_RATE = 0.0015;
const HOVER_RADIUS_PX = 9;
/** A drag shorter than this many pixels is a tap. */
const TAP_SLOP_PX = 8;
/** What one arrow key press moves the keyboard cursor, in pixels at the current zoom. */
const KEY_STEP_PX = 14;

export type MapMode = "look" | "area" | "line";
export interface MapLine {
  from: Position;
  to?: Position;
}

/**
 * The canvas: every point at once, zoom and pan, hover and click, and (in Area and Line) a box or a line drawn on it.
 * Draws and reports gestures only; what to show and what a gesture means comes from props. Points are one canvas
 * and what the person draws on them another, so dragging a box never redraws tens of thousands of dots.
 */
export function MapCanvas({
  x,
  y,
  dots,
  selected,
  mode,
  area,
  line,
  onHover,
  onPick,
  onArea,
  onLine,
}: {
  x: Float32Array;
  y: Float32Array;
  /** How the points look; ones that stand back cannot be picked. */
  dots: Omit<DotStyle, "light" | "zoom">;
  selected: number | null;
  mode: MapMode;
  area: Box | null;
  line: MapLine | null;
  onHover: (index: number | null, at: { x: number; y: number } | null) => void;
  onPick: (index: number) => void;
  onArea: (box: Box | null) => void;
  onLine: (line: MapLine | null) => void;
}) {
  const theme = useThemeVersion();
  const host = useRef<HTMLDivElement>(null);
  const points = useRef<HTMLCanvasElement | null>(null);
  const [painter, attach] = usePainter();
  const holdPoints = useCallback(
    (element: HTMLCanvasElement | null) => {
      points.current = element;
      return attach(element);
    },
    [attach],
  );
  const overlay = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 800, height: 560 });
  const base = useMemo(() => fitView(size.width, size.height), [size]);
  // A view someone made belongs to the size it was made at; a resize goes back to the whole map.
  const [custom, setCustom] = useState<{ at: View; view: View } | null>(null);
  const view = custom && custom.at === base ? custom.view : base;
  const setView = useCallback(
    (next: View | ((current: View) => View)) =>
      setCustom((previous) => {
        const current = previous && previous.at === base ? previous.view : base;
        return { at: base, view: typeof next === "function" ? next(current) : next };
      }),
    [base],
  );
  const grid = useMemo(() => new PointGrid(x, y), [x, y]);
  const gesture = useRef<{
    pointers: Map<number, { x: number; y: number }>;
    moved: boolean;
    pinch: number;
    /** Where the finger went down: on the map, and on screen. */
    start: Position;
    startPx: { x: number; y: number };
  }>({ pointers: new Map(), moved: false, pinch: 0, start: [0, 0], startPx: { x: 0, y: 0 } });
  // A box or line being dragged, and the keyboard's cursor and the corner it has set, before they are handed up.
  // Each remembers the mode it belongs to: a half-drawn box does not survive a change of what a tap does.
  const [draftIn, setDraftIn] = useState<{ mode: MapMode; value: { area?: Box; line?: MapLine } } | null>(null);
  const [cursor, setCursor] = useState<Position | null>(null);
  const [anchorIn, setAnchorIn] = useState<{ mode: MapMode; at: Position } | null>(null);
  const draft = draftIn && draftIn.mode === mode ? draftIn.value : null;
  const anchor = anchorIn && anchorIn.mode === mode ? anchorIn.at : null;
  const setDraft = (value: { area?: Box; line?: MapLine } | null) => setDraftIn(value && { mode, value });
  const setAnchor = (at: Position | null) => setAnchorIn(at && { mode, at });

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const measure = () => {
      const width = Math.max(280, element.clientWidth);
      const height = Math.max(360, Math.min(720, width * 0.7));
      setSize((current) => (current.width === width && current.height === height ? current : { width, height }));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // One redraw per change: never a running loop. Panning paints what is loaded; only a new zoom or colour loads again.
  const order = useMemo(() => drawOrder(x.length), [x]);
  const zoomed = view.scale / base.scale;
  const looks = useMemo(() => dotLooks({ ...dots, light: theme === "light", zoom: zoomed }), [dots, theme, zoomed]);
  useEffect(() => painter?.load({ x, y }, looks, order), [painter, x, y, looks, order]);
  useEffect(() => painter?.flat(view, size.width, size.height), [painter, x, y, looks, order, view, size]);

  const shownArea = useMemo(
    () => draft?.area ?? (anchor && mode === "area" && cursor ? boxOf(anchor, cursor) : area),
    [draft, anchor, mode, cursor, area],
  );
  const shownLine = useMemo(
    () => draft?.line ?? (anchor && mode === "line" && cursor ? { from: anchor, to: cursor } : line),
    [draft, anchor, mode, cursor, line],
  );
  useEffect(() => {
    const element = overlay.current;
    const context = element && sizeCanvas(element, size.width, size.height);
    if (!context) return;
    drawOverlay(context, {
      view,
      width: size.width,
      height: size.height,
      colour: token("text"),
      casing: token("bg"),
      ring: mode === "look" && selected !== null ? [x[selected]!, y[selected]!] : undefined,
      area: mode === "area" ? (shownArea ?? undefined) : undefined,
      line: mode === "line" ? (shownLine ?? undefined) : undefined,
      cursor: mode !== "look" && cursor ? cursor : undefined,
    });
  }, [view, size, selected, mode, shownArea, shownLine, cursor, x, y, theme]);

  const point = useCallback((event: { clientX: number; clientY: number }) => {
    const rect = points.current!.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }, []);
  const mapAt = (at: { x: number; y: number }): Position => toMap(view, size.width, size.height, at.x, at.y);

  const lookup = (sx: number, sy: number) => {
    const [mx, my] = toMap(view, size.width, size.height, sx, sy);
    const found = grid.nearest(mx, my, HOVER_RADIUS_PX / view.scale, (i) => dots.faded?.[i] === 1);
    return found >= 0 ? found : null;
  };

  // The wheel zooms the map and must not also scroll the page: React's wheel handler is passive and
  // cannot prevent that, so the listener is added directly.
  useEffect(() => {
    const element = points.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const at = point(event);
      setView((current) =>
        zoomAt(current, base, size.width, size.height, at.x, at.y, Math.exp(-event.deltaY * WHEEL_ZOOM_RATE)),
      );
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [point, base, size, setView]);

  const zoom = (factor: number, at = { x: size.width / 2, y: size.height / 2 }) =>
    setView((current) => zoomAt(current, base, size.width, size.height, at.x, at.y, factor));

  const clamp = (v: number) => Math.min(1, Math.max(0, v));
  const onKeyDown = (event: React.KeyboardEvent) => {
    const arrows: Record<string, [number, number]> = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    };
    const arrow = arrows[event.key];
    if (event.key === "+" || event.key === "=") zoom(1.6);
    else if (event.key === "-") zoom(1 / 1.6);
    else if (event.key === "0") setView(base);
    else if (arrow && mode === "look") setView((current) => panBy(current, base, -arrow[0] * 60, -arrow[1] * 60));
    else if (arrow) {
      const step = (event.shiftKey ? 5 : 1) * (KEY_STEP_PX / view.scale);
      const from = cursor ?? ([0.5, 0.5] as const);
      setCursor([clamp(from[0] + arrow[0] * step), clamp(from[1] + arrow[1] * step)]);
    } else if ((event.key === "Enter" || event.key === " ") && mode !== "look") {
      const here = cursor ?? ([0.5, 0.5] as const);
      if (!anchor) {
        setCursor(here);
        setAnchor(here);
        if (mode === "area") onArea(null);
        else onLine({ from: here });
      } else {
        setAnchor(null);
        if (mode === "area") onArea(boxOf(anchor, here));
        else onLine({ from: anchor, to: here });
      }
    } else if (event.key === "Escape" && mode !== "look") {
      setAnchor(null);
      if (mode === "area") onArea(null);
      else onLine(null);
    } else return;
    event.preventDefault();
  };

  return (
    <div ref={host} className="relative">
      <canvas
        ref={holdPoints}
        // A map is not a picture: it takes keys. The help text says which.
        role="application"
        aria-roledescription="map"
        aria-label="Map of your library: songs that sound alike sit close together"
        aria-describedby="map-keys"
        tabIndex={0}
        style={{ width: size.width, height: size.height, touchAction: "none" }}
        className="w-full cursor-grab rounded-card bg-surface active:cursor-grabbing"
        onKeyDown={onKeyDown}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          const state = gesture.current;
          const here = point(event.nativeEvent);
          state.pointers.set(event.pointerId, here);
          state.moved = false;
          state.pinch = 0;
          state.start = mapAt(here);
          state.startPx = here;
        }}
        onPointerMove={(event) => {
          const state = gesture.current;
          const here = point(event.nativeEvent);
          const before = state.pointers.get(event.pointerId);
          if (!before) {
            if (mode !== "look") return;
            const found = lookup(here.x, here.y);
            onHover(found, found === null ? null : here);
            return;
          }
          if (state.pointers.size === 2) {
            state.pointers.set(event.pointerId, here);
            const [a, b] = [...state.pointers.values()] as [{ x: number; y: number }, { x: number; y: number }];
            const gap = Math.hypot(a.x - b.x, a.y - b.y);
            if (state.pinch > 0) zoom(gap / state.pinch, { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
            state.pinch = gap;
            state.moved = true;
            setDraft(null);
            return;
          }
          const dx = here.x - before.x;
          const dy = here.y - before.y;
          if (mode === "look") {
            if (Math.abs(dx) + Math.abs(dy) > 0 && (state.moved || Math.hypot(dx, dy) > 3)) {
              state.moved = true;
              setView((current) => panBy(current, base, dx, dy));
              state.pointers.set(event.pointerId, here);
              onHover(null, null);
            }
            return;
          }
          // Area and Line measure from where the finger went down, not from the last move.
          const down = state.start;
          const [px, py] = mapAt(here);
          if (state.moved || Math.hypot(here.x - state.startPx.x, here.y - state.startPx.y) > TAP_SLOP_PX) {
            state.moved = true;
            const to: Position = [clamp(px), clamp(py)];
            setDraft(mode === "area" ? { area: boxOf(down, to) } : { line: { from: down, to } });
          }
        }}
        onPointerUp={(event) => {
          const state = gesture.current;
          const here = point(event.nativeEvent);
          const wasClick = state.pointers.has(event.pointerId) && !state.moved && state.pointers.size === 1;
          const drawn = state.pointers.has(event.pointerId) && state.pointers.size === 1 ? draft : null;
          state.pointers.delete(event.pointerId);
          state.pinch = 0;
          if (mode === "look") {
            if (wasClick) {
              const found = lookup(here.x, here.y);
              if (found !== null) onPick(found);
            }
            return;
          }
          if (drawn?.area) onArea(drawn.area);
          else if (drawn?.line) onLine(drawn.line);
          else if (wasClick && mode === "line") {
            const tap = mapAt(here);
            const place: Position = [clamp(tap[0]), clamp(tap[1])];
            onLine(line && !line.to ? { from: line.from, to: place } : { from: place });
          } else if (wasClick && mode === "area") onArea(null);
          setDraft(null);
        }}
        onPointerCancel={(event) => {
          gesture.current.pointers.delete(event.pointerId);
          setDraft(null);
        }}
        onPointerLeave={() => onHover(null, null)}
        onBlur={() => {
          setCursor(null);
          setAnchor(null);
        }}
      />
      <canvas
        ref={overlay}
        aria-hidden="true"
        style={{ width: size.width, height: size.height }}
        className="pointer-events-none absolute inset-0 w-full"
      />
      <p id="map-keys" className="sr-only">
        {MAP_KEYS}
      </p>
      <div className="absolute right-3 top-3 flex flex-col gap-1">
        <IconButton label="Zoom in" onClick={() => zoom(1.6)} className="pointer-coarse:size-11">
          <Plus className="size-4" />
        </IconButton>
        <IconButton label="Zoom out" onClick={() => zoom(1 / 1.6)} className="pointer-coarse:size-11">
          <Minus className="size-4" />
        </IconButton>
        <IconButton label="Show the whole map" onClick={() => setView(base)} className="pointer-coarse:size-11">
          <Scan className="size-4" />
        </IconButton>
      </div>
    </div>
  );
}
