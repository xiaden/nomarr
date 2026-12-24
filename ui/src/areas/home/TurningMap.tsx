import { Pause, Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { usePainter } from "@/areas/explore/usePainter";
import type { Places } from "@/areas/explore/mapPaint";
import { IconButton } from "@/ui/Button";

import { type Rotation, downwards, rightwards, followedBy } from "./rotation";

/** One turn. 30 seconds is the default of a common 3-D viewer (three.js). */
export const TURN_MS = 30_000;
/**
 * The axis the map turns around leans this much, so the turning shows depth. It belongs to the view, not to the map:
 * however someone drags the map, it goes on turning to the right.
 */
const LEAN = downwards(-0.35);
/** Radians per pixel dragged. */
const DRAG_RATE = 0.008;
/** Longest step of one frame: after a pause the map goes on from where it was instead of jumping. */
const MAX_STEP_MS = 50;

const wantsStill = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/**
 * The library in space, turning slowly. It rests while the page or the map is out of sight, while it is dragged, when
 * someone stops it, and from the start for people who asked their system for less motion.
 */
export function TurningMap({
  places,
  looks,
  order,
  width,
  height,
  label,
}: {
  places: Places;
  looks: Float32Array;
  order: Uint32Array;
  width: number;
  height: number;
  label: string;
}) {
  const [painter, attach] = usePainter();
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const hold = useCallback(
    (element: HTMLCanvasElement | null) => {
      canvas.current = element;
      return attach(element);
    },
    [attach],
  );
  /** How far the map has been turned, by itself and by hand. */
  const turned = useRef<Rotation>(rightwards(0));
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [turning, setTurning] = useState(() => !wantsStill());
  const [inView, setInView] = useState(true);

  useEffect(() => {
    if (!painter) return;
    painter.load(places, looks, order);
    painter.turned(followedBy(turned.current, LEAN), width, height);
  }, [painter, places, looks, order, width, height]);

  useEffect(() => {
    if (!canvas.current || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(([entry]) => setInView(entry?.isIntersecting ?? true));
    observer.observe(canvas.current);
    return () => observer.disconnect();
  }, []);

  // The browser itself stops asking for frames while the page is hidden.
  useEffect(() => {
    if (!painter?.turns || !turning || !inView) return;
    let last: number | null = null;
    let frame = requestAnimationFrame(function step(now) {
      if (!drag.current && last !== null) {
        const step = (Math.min(MAX_STEP_MS, now - last) * 2 * Math.PI) / TURN_MS;
        turned.current = followedBy(turned.current, rightwards(step));
        painter.turned(followedBy(turned.current, LEAN), width, height);
      }
      last = now;
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [painter, turning, inView, width, height]);

  return (
    <div className="relative">
      <canvas
        ref={hold}
        role="img"
        aria-label={label}
        // Sideways drags turn the map; an upward swipe on a phone still scrolls the page.
        style={{ width, height, touchAction: "pan-y" }}
        className="w-full cursor-grab rounded-lg bg-raised active:cursor-grabbing"
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          drag.current = { x: event.clientX, y: event.clientY };
        }}
        onPointerMove={(event) => {
          if (!drag.current) return;
          const right = rightwards((event.clientX - drag.current.x) * DRAG_RATE);
          const down = downwards((event.clientY - drag.current.y) * DRAG_RATE);
          turned.current = followedBy(followedBy(turned.current, right), down);
          drag.current = { x: event.clientX, y: event.clientY };
          painter?.turned(followedBy(turned.current, LEAN), width, height);
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
      />
      {painter?.turns && (
        <IconButton
          label={turning ? "Stop turning" : "Turn the map"}
          onClick={() => setTurning(!turning)}
          className="absolute right-2 top-2"
        >
          {turning ? <Pause className="size-4" /> : <Play className="size-4" />}
        </IconButton>
      )}
    </div>
  );
}
