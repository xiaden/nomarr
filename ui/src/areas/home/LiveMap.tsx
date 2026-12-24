import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";

import { liveMapCaption, LIVE_MAP_EMPTY } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { token } from "@/lib/cn";
import { formatCount } from "@/lib/format";
import { mapIsBusy } from "@/lib/indexes";
import { useThemeVersion } from "@/lib/theme";
import { Card } from "@/ui/Card";
import { IndexState } from "@/ui/IndexState";
import { Status } from "@/ui/Status";

import { fitView } from "@/areas/explore/libraryMap";
import {
  LIVE_POINTS_MIN_GAP_MS,
  LIVE_STATUS_BUSY_MS,
  LIVE_STATUS_IDLE_MS,
  MIN_SONGS_FOR_MAP,
  type MapPoints,
  fetchMapPoints,
  mapCardState,
  pointsFetchDelay,
  withArrivalsLast,
} from "@/areas/explore/mapData";
import { drawPoints, sizeCanvas } from "@/areas/explore/mapDraw";

/** What is on screen, and what was there when the card opened or the map was last drawn whole. */
interface Shown {
  points: MapPoints;
  /** How many of them, the last ones, arrived while the card was open: they are drawn bright. */
  arrived: number;
  before: MapPoints;
}

/**
 * Home's map card: the real library map, drawn once per change on one canvas (no element per song). Songs that arrive
 * while it is open appear as bright dots without moving the others; when the layout is rebuilt it is drawn whole again.
 * It asks the light status call how things stand and reads the points only when the count or the layout changed, at
 * most every 10 seconds, and never while the page is hidden. Nothing on it moves by itself.
 */
export function LiveMap() {
  const theme = useThemeVersion();
  const status = useQuery({
    queryKey: ["library-map", "live-status"],
    queryFn: async () => unwrap(await api.GET("/api/web/library-map/status", { params: { query: {} } })),
    // Often while a build or a placement runs (progress), slowly otherwise; React Query pauses it while the page is hidden.
    refetchInterval: (query) => (mapIsBusy(query.state.data) ? LIVE_STATUS_BUSY_MS : LIVE_STATUS_IDLE_MS),
  });
  const state = mapCardState(status.data);
  // The same thing the map was last read as: a change in either makes the points worth reading again.
  const version = state === "ready" ? `${status.data?.built_at_ms}-${status.data?.songs}` : null;

  const [shown, setShown] = useState<Shown | null>(null);
  const lastRead = useRef<number | null>(null);
  const [readError, setReadError] = useState<string | null>(null);
  useEffect(() => {
    if (!version) return;
    let cancelled = false;
    const read = async () => {
      lastRead.current = Date.now();
      try {
        const next = await fetchMapPoints();
        if (cancelled) return;
        setReadError(null);
        setShown((current) => {
          // A first read or a map drawn again starts a new "before"; added songs keep the old one.
          const grown = current && withArrivalsLast(current.before, next);
          return grown ? { ...grown, before: current.before } : { points: next, arrived: 0, before: next };
        });
      } catch (error) {
        if (!cancelled) setReadError(error instanceof Error ? error.message : "Could not read the map.");
      }
    };
    const whenVisible = () => {
      if (document.visibilityState === "hidden") {
        document.addEventListener("visibilitychange", whenVisible, { once: true });
        return;
      }
      void read();
    };
    const timer = setTimeout(whenVisible, pointsFetchDelay(Date.now(), lastRead.current, LIVE_POINTS_MIN_GAP_MS));
    return () => {
      cancelled = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", whenVisible);
    };
  }, [version]);

  // The box that sizes the canvas exists only once there is a map, so measuring starts then.
  const hasHost = state === "ready";
  const host = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ width: 320, height: 280 });
  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const measure = () => {
      const width = Math.max(240, element.clientWidth);
      const height = Math.round(Math.min(420, Math.max(240, width * 0.75)));
      setSize((current) => (current.width === width && current.height === height ? current : { width, height }));
    };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasHost]);

  const base = useMemo(() => fitView(size.width, size.height), [size]);
  const fresh = shown?.arrived ?? 0;
  // One draw per change: the points, a new size or a new theme.
  useEffect(() => {
    const element = canvas.current;
    const context = element && shown && sizeCanvas(element, size.width, size.height);
    if (!context || !shown) return;
    drawPoints(context, {
      x: shown.points.x,
      y: shown.points.y,
      view: base,
      base,
      width: size.width,
      height: size.height,
      palette: [token("accent")],
      accent: token("accent"),
      fallback: token("muted"),
      tierAlpha: [],
      highlightFrom: fresh > 0 ? shown.points.x.length - fresh : undefined,
      highlight: token("text"),
    });
  }, [shown, size, base, fresh, theme]);

  const build = status.data?.build;
  const count = shown?.points.x.length ?? status.data?.songs ?? 0;
  return (
    <Card aria-labelledby="live-map-title">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 id="live-map-title" className="text-lg font-semibold">
          Your library
        </h2>
        <Link
          to="/explore"
          className="inline-flex h-8 items-center justify-center rounded-lg bg-raised px-3 text-sm font-medium text-text transition-colors hover:bg-hover pointer-coarse:h-11"
        >
          Explore the map
        </Link>
      </div>
      {state === "loading" && !status.isError && <Status kind="loading">Looking for the map…</Status>}
      {status.isError && <Status kind="error">{status.error.message}</Status>}
      {state === "none" && (
        <div className="rounded-lg bg-raised p-4 text-sm text-muted">
          <b className="text-text">No map yet</b>
          <p className="mt-1">{LIVE_MAP_EMPTY(MIN_SONGS_FOR_MAP)}</p>
        </div>
      )}
      {(state === "building" || state === "failed") && build && (
        <IndexState
          name="library map"
          status={{
            ready: false,
            building: build.running,
            error: build.error,
            gave_up: build.gave_up,
            done: build.done,
            total: build.total,
          }}
          buildingText="Building the library map…"
        />
      )}
      {state === "ready" && (
        <div ref={host}>
          {readError && <Status kind="error">{readError}</Status>}
          {shown ? (
            <canvas
              ref={canvas}
              role="img"
              aria-label={`Map of ${formatCount(count)} songs. Songs that sound alike are close together.`}
              style={{ width: size.width, height: size.height }}
              className="w-full rounded-lg bg-raised"
            />
          ) : (
            !readError && <Status kind="loading">Loading the map…</Status>
          )}
          <p className="mt-2 text-sm text-muted" aria-live="polite">
            {liveMapCaption(count, fresh, build?.running ? (build.kind ?? "") : "")}
          </p>
          {build?.error && (
            <Status kind="error" className="mt-2">
              {`Updating the map failed: ${build.error}`}
            </Status>
          )}
        </div>
      )}
    </Card>
  );
}
