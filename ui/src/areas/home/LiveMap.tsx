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

import { MapLegend } from "@/areas/explore/MapLegend";
import { dotLooks, drawOrder, moodColour } from "@/areas/explore/mapDots";
import {
  LIVE_POINTS_MIN_GAP_MS,
  LIVE_STATUS_BUSY_MS,
  LIVE_STATUS_IDLE_MS,
  MIN_SONGS_FOR_MAP,
  NO_MOOD,
  type SpacePoints,
  type StrongestMoods,
  fetchMapSpace,
  fetchWholeMap,
  mapCardState,
  matchPoints,
  pointsFetchDelay,
} from "@/areas/explore/mapData";

import { TurningMap } from "./TurningMap";

/** The map read whole, points and colours: when the card opened, and again when it was drawn again. */
interface WholeMap {
  points: SpacePoints;
  moods: StrongestMoods;
}

/** What is on screen: the points now, and for each which point of `whole` it is, or -1 when it arrived since. */
interface Shown {
  points: SpacePoints;
  from: Int32Array | null;
  whole: WholeMap;
}

/**
 * Home's map card: the library in space, turning slowly, each song in the colour of its strongest mood. Songs that
 * arrive while it is open appear as bright dots without moving the others; when the layout is rebuilt it is drawn whole
 * again.
 * It asks the light status call how things stand and reads the points only when the count or the layout changed, at
 * most every 10 seconds, and never while the page is hidden. Colours are read with the whole map only: they are
 * the costly read, and a song that just arrived is bright anyway.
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
  const whole = useRef<WholeMap | null>(null);
  const lastRead = useRef<number | null>(null);
  const [readError, setReadError] = useState<string | null>(null);
  useEffect(() => {
    if (!version) return;
    let cancelled = false;
    const read = async () => {
      lastRead.current = Date.now();
      try {
        const held = whole.current;
        const points = held && (await fetchMapSpace());
        const from = held && points && matchPoints(held.points, points);
        let next: Shown;
        if (held && points && from) next = { points, from, whole: held };
        else {
          const read = await fetchWholeMap();
          next = { points: read.points, from: null, whole: read };
        }
        if (cancelled) return;
        whole.current = next.whole;
        setReadError(null);
        setShown(next);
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

  const [picked, setPicked] = useState<number | null>(null);
  const { looks, order, fresh } = useMemo(() => {
    const { codes, strength, moods } = shown?.whole.moods ?? {
      codes: new Uint8Array(0),
      strength: new Uint8Array(0),
      moods: [],
    };
    const from = shown?.from ?? Int32Array.from(codes, (_, i) => i);
    const arrived = Uint8Array.from(from, (i) => (i < 0 ? 1 : 0));
    const codeNow = Uint8Array.from(from, (i) => (i < 0 ? NO_MOOD : codes[i]!));
    return {
      looks: dotLooks({
        codes: codeNow,
        strength: Uint8Array.from(from, (i) => (i < 0 ? 0 : strength[i]!)),
        palette: moods.map((mood) => moodColour(mood.name)),
        other: token("muted"),
        faded: picked === null ? undefined : codeNow.map((code) => (code === picked ? 0 : 1)),
        fresh: arrived,
        freshColour: token("text"),
        light: theme === "light",
      }),
      order: drawOrder(from.length, arrived),
      fresh: arrived.reduce((n, one) => n + one, 0),
    };
  }, [shown, picked, theme]);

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
            <>
              <TurningMap
                places={shown.points}
                looks={looks}
                order={order}
                width={size.width}
                height={size.height}
                label={`Map of ${formatCount(count)} songs. Songs that sound alike are close together.`}
              />
              <div className="mt-2">
                <MapLegend
                  label="Strongest mood"
                  entries={shown.whole.moods.moods.map((mood, code) => ({
                    ...mood,
                    code,
                    colour: moodColour(mood.name),
                  }))}
                  picked={picked}
                  onPick={setPicked}
                />
              </div>
            </>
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
