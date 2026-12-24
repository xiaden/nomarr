import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";

import {
  LIBRARY_MAP_BUILD,
  LIBRARY_MAP_COLOUR,
  LIBRARY_MAP_INTRO,
  LIBRARY_MAP_WHY,
  MAP_LOOKS_WRONG,
  MAP_REDRAW_LINK,
  MAP_STALE,
} from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { formatCount } from "@/lib/format";
import { type MapStatus, useMapBuild, useMapStatus } from "@/lib/indexes";
import { type Song } from "@/lib/songs";
import { token } from "@/lib/cn";
import { useThemeVersion } from "@/lib/theme";
import { Card } from "@/ui/Card";
import { Label, Select } from "@/ui/Field";
import { IndexState } from "@/ui/IndexState";
import { Advanced, Explain } from "@/ui/Layers";
import { Segmented } from "@/ui/Segmented";
import { Status } from "@/ui/Status";

import { FAMILY_COLOURS, PointGrid, decodeBytes } from "./libraryMap";
import { MapCanvas, type MapLine, type MapMode } from "./MapCanvas";
import { MapLegend } from "./MapLegend";
import { type DotStyle, moodColour } from "./mapDots";
import { MapHelp, AreaResult, LineResult, PickedResult } from "./MapResults";
import { type MapSong, fetchMapPoints, fetchStrongestMoods } from "./mapData";
import type { Box, Position } from "./mapPick";
import { SongPanel } from "./SongPanel";

const STRONGEST = "strongest";
const GENRE = "genre";
/** Mood tiers (1 loose, 2 regular, 3 strict) as the strength their dots are drawn with. */
const TIER_STRENGTH = [0, 0, 128, 255] as const;
/** Two places this close are the same dot: under half of the 16-bit step the server sends. */
const SAME_PLACE = 0.000007;
type Layout = MapStatus["built_at_ms"];

function MapBuildState({ status, onBuild, pending }: { status: MapStatus; onBuild?: () => void; pending?: boolean }) {
  return (
    <IndexState
      name="library map"
      status={{
        ready: status.ready,
        building: status.build.running,
        error: status.build.error,
        gave_up: status.build.gave_up,
        done: status.build.done,
        total: status.build.total,
        songs: status.songs,
        stale: (status.waiting ?? 0) > 0,
      }}
      onBuild={onBuild}
      pending={pending}
      updatingText={status.build.kind === "place" ? "Placing new songs on the map…" : "Rebuilding the library map…"}
      buildingText="Building the library map…"
      notBuiltText="The library map isn't built yet. Nomarr builds it once songs are analysed."
    />
  );
}

/** Titles and artists for the points someone points at: fetched one at a time, kept, never all at once. */
function usePointSongs(token: string | undefined, backbone: string | undefined, onStale: () => void) {
  const cache = useRef(new Map<string, Map<number, MapSong>>());
  const [, bump] = useState(0);
  const pending = useRef(new Set<number>());
  const bucket = (key: string) => cache.current.get(key) ?? cache.current.set(key, new Map()).get(key)!;
  const request = useCallback(
    async (index: number) => {
      if (!token) return;
      const known = bucket(token);
      if (known.has(index) || pending.current.has(index)) return;
      pending.current.add(index);
      try {
        const result = await api.POST("/api/web/library-map/songs", { body: { token, indices: [index], backbone } });
        if (result.response.status === 409) return onStale();
        for (const song of unwrap(result).songs) known.set(song.index, song);
        bump((n) => n + 1);
      } catch {
        /* the next hover asks again */
      } finally {
        pending.current.delete(index);
      }
    },
    [token, backbone, onStale],
  );
  const get = (index: number | null) => (index === null || !token ? undefined : cache.current.get(token)?.get(index));
  return { get, request };
}

const MODES = ["look", "area", "line"] as const;
const MODE_LABELS = { look: "Look", area: "Area", line: "Line" } as const;

function MapView({ status, backbone }: { status: MapStatus; backbone: string | undefined }) {
  const queryClient = useQueryClient();
  const theme = useThemeVersion();
  const points = useQuery({
    queryKey: ["library-map", "points", status.backbone, status.built_at_ms, status.songs],
    queryFn: () => fetchMapPoints(backbone),
    staleTime: Infinity,
  });
  const [colourBy, setColourBy] = useState<string>(STRONGEST);
  const byOneMood = colourBy !== GENRE && colourBy !== STRONGEST;
  const moods = useQuery({
    queryKey: ["library-map", "moods", status.backbone, status.built_at_ms],
    queryFn: async () => unwrap(await api.GET("/api/web/library-map/moods", { params: { query: { backbone } } })).moods,
    staleTime: 60_000,
  });
  const strongest = useQuery({
    queryKey: ["library-map", "strongest-mood", status.backbone, points.data?.token],
    enabled: colourBy === STRONGEST && Boolean(points.data),
    queryFn: () => fetchStrongestMoods(backbone),
    staleTime: 60_000,
  });
  // Read whatever the colours show: a picked song and a box both name the genre family.
  const genre = useQuery({
    queryKey: ["library-map", "genre", status.backbone, points.data?.token],
    enabled: Boolean(points.data),
    queryFn: async () => {
      const data = unwrap(await api.GET("/api/web/library-map/colours/genre", { params: { query: { backbone } } }));
      return { token: data.token, families: data.families, codes: decodeBytes(data.codes) };
    },
    staleTime: 60_000,
  });
  const mood = useQuery({
    queryKey: ["library-map", "mood", colourBy, status.backbone, points.data?.token],
    enabled: byOneMood && Boolean(points.data),
    queryFn: async () => {
      const data = unwrap(
        await api.GET("/api/web/library-map/colours/mood", { params: { query: { mood: colourBy, backbone } } }),
      );
      return { token: data.token, carriers: data.carriers, tiers: decodeBytes(data.tiers) };
    },
    staleTime: 60_000,
  });
  const [isolated, setIsolated] = useState<number | null>(null);

  // Colours index the points of one map revision: colours read under another token belong to other
  // points, so they are not drawn, and the points are read again to catch up.
  const drawn = points.data?.token;
  const genreData = genre.data && genre.data.token === drawn ? genre.data : undefined;
  const strongestData = strongest.data && strongest.data.token === drawn ? strongest.data : undefined;
  const moodData = mood.data && mood.data.token === drawn ? mood.data : undefined;
  const behind =
    drawn !== undefined &&
    ((strongest.data !== undefined && strongest.data.token !== drawn) ||
      (genre.data !== undefined && genre.data.token !== drawn) ||
      (mood.data !== undefined && mood.data.token !== drawn));
  useEffect(() => {
    if (behind) void queryClient.invalidateQueries({ queryKey: ["library-map", "points"] });
  }, [behind, queryClient]);

  const count = points.data?.x.length ?? 0;
  const dots = useMemo((): Omit<DotStyle, "light" | "zoom"> => {
    const other = token("muted");
    const shown = colourBy === STRONGEST ? strongestData : colourBy === GENRE ? genreData : undefined;
    if (shown)
      return {
        codes: shown.codes,
        strength: "strength" in shown ? shown.strength : undefined,
        palette: "moods" in shown ? shown.moods.map((item) => moodColour(item.name)) : FAMILY_COLOURS,
        other,
        faded: isolated === null ? undefined : shown.codes.map((code) => (code === isolated ? 0 : 1)),
      };
    if (byOneMood && moodData)
      return {
        codes: new Uint8Array(count),
        strength: moodData.tiers.map((tier) => TIER_STRENGTH[tier] ?? 0),
        palette: [token("accent")],
        other,
        faded: moodData.tiers.map((tier) => (tier === 0 ? 1 : 0)),
      };
    return { codes: new Uint8Array(count), palette: [other], other }; // the colours are still on their way
    // `theme` is not read here, but the colours above come from it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [colourBy, byOneMood, isolated, strongestData, genreData, moodData, count, theme]);
  const grid = useMemo(() => (points.data ? new PointGrid(points.data.x, points.data.y) : null), [points.data]);

  // Any change renumbers the points, so an index belongs to one token. A place on the map stays right until the map is
  // drawn again (`built_at_ms`), so the box, the line and the picked dot are kept as places while new songs arrive.
  const mapToken = points.data?.token;
  const layout = status.built_at_ms;
  const [mode, setMode] = useState<MapMode>("look");
  const [hoverAt, setHover] = useState<{ index: number; at: { x: number; y: number }; map?: string } | null>(null);
  const [pickedAt, setPicked] = useState<{ at: Position; layout: Layout } | null>(null);
  const [areaAt, setArea] = useState<{ box: Box; layout: Layout } | null>(null);
  const [lineAt, setLine] = useState<{ line: MapLine; layout: Layout } | null>(null);
  const hover = hoverAt?.map === mapToken ? hoverAt : null;
  const pickedIndex =
    grid && pickedAt && pickedAt.layout === layout ? grid.nearest(pickedAt.at[0], pickedAt.at[1], SAME_PLACE) : -1;
  const picked = pickedIndex >= 0 ? pickedIndex : null;
  const area = areaAt && areaAt.layout === layout ? areaAt.box : null;
  const line = lineAt && lineAt.layout === layout ? lineAt.line : null;
  // What this mode had drawn went with the old layout: say so instead of just forgetting it.
  const forgot =
    (mode === "area" && areaAt !== null && !area) ||
    (mode === "line" && lineAt !== null && !line) ||
    (mode === "look" && pickedAt !== null && pickedAt.layout !== layout);
  const [open, setOpen] = useState<Song | null>(null);
  const stale = useCallback(() => void queryClient.invalidateQueries({ queryKey: ["library-map"] }), [queryClient]);
  const songs = usePointSongs(points.data?.token, backbone, stale);
  const hoverTimer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    clearTimeout(hoverTimer.current);
    if (!hover) return;
    hoverTimer.current = setTimeout(() => void songs.request(hover.index), 120);
    return () => clearTimeout(hoverTimer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hover?.index]);

  useEffect(() => {
    if (picked !== null) {
      void songs.request(picked);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [picked]);

  // On a phone the result is under the map, out of sight: bring its top into view once something is picked.
  const result = useRef<HTMLDivElement>(null);
  const resultKey = mode === "look" ? pickedAt : mode === "area" ? areaAt : lineAt?.line.to ? lineAt : null;
  useEffect(() => {
    const top = result.current;
    if (!resultKey || !top || top.getBoundingClientRect().top < window.innerHeight - 160) return;
    const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    // "end", because "nearest" leaves an element without height where it is.
    top.scrollIntoView?.({ block: "end", behavior: calm ? "auto" : "smooth" });
  }, [resultKey]);

  const openSong = useMutation({
    mutationFn: async (fileId: string) =>
      unwrap(await api.POST("/api/web/library/file/by-ids", { body: { file_ids: [fileId] } })).files[0] ?? null,
    onSuccess: (song) => setOpen(song),
  });

  if (points.isError) return <Status kind="error">{points.error.message}</Status>;
  if (!points.data || !grid || !mapToken) return <Status kind="loading">Loading the map…</Status>;
  const hovered = songs.get(hover?.index ?? null);
  const pickedSong = songs.get(picked);
  const legend = (
    colourBy === STRONGEST
      ? strongest.data?.moods.map((item, code) => ({ ...item, code, colour: moodColour(item.name) }))
      : colourBy === GENRE
        ? genre.data?.families.map((item, code) => ({ ...item, code, colour: FAMILY_COLOURS[code] ?? token("muted") }))
        : undefined
  )?.filter((entry) => entry.count > 0);
  const familyOf = (index: number | null) =>
    index !== null && genreData ? genreData.families[genreData.codes[index]!]?.name : undefined;
  const areaFamily = (() => {
    if (!area || !genreData) return undefined;
    const tally = new Map<number, number>();
    const { x, y } = points.data;
    for (let i = 0; i < count; i++) {
      if (x[i]! < area.left || x[i]! > area.right || y[i]! < area.top || y[i]! > area.bottom) continue;
      tally.set(genreData.codes[i]!, (tally.get(genreData.codes[i]!) ?? 0) + 1);
    }
    const best = [...tally].sort((a, b) => b[1] - a[1])[0];
    const name = best ? genreData.families[best[0]]?.name : undefined;
    return name === "Other" ? undefined : name;
  })();

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:items-start">
      <Card className="flex flex-col gap-3" aria-label="Library map">
        <div className="flex flex-wrap items-center gap-3">
          <Segmented
            label="What a tap does"
            value={mode}
            options={MODES}
            labels={MODE_LABELS}
            onChange={setMode}
            className="[&_button]:min-h-9 pointer-coarse:[&_button]:min-h-11"
          />
          <Label text="Colour by" className="flex flex-row flex-wrap items-center gap-2 text-sm">
            <Select
              className="w-48 pointer-coarse:h-11"
              value={colourBy}
              onChange={(event) => {
                setColourBy(event.target.value);
                setIsolated(null);
              }}
            >
              <option value={STRONGEST}>Strongest mood</option>
              <option value={GENRE}>Genre family</option>
              {moods.data?.map((item) => (
                <option key={item.name} value={item.name}>
                  Mood: {item.name} ({formatCount(item.count)})
                </option>
              ))}
            </Select>
          </Label>
          <span className="text-sm text-muted">
            {formatCount(count)} songs
            {byOneMood && mood.data ? ` · ${formatCount(mood.data.carriers)} carry this mood` : ""}
          </span>
        </div>
        <div className="relative">
          <MapCanvas
            x={points.data.x}
            y={points.data.y}
            dots={dots}
            selected={picked}
            mode={mode}
            area={area}
            line={line}
            onHover={(index, at) => setHover(index === null || at === null ? null : { index, at, map: mapToken })}
            onPick={(index) => setPicked({ at: [points.data.x[index]!, points.data.y[index]!], layout })}
            onArea={(box) => setArea(box ? { box, layout } : null)}
            onLine={(next) => setLine(next ? { line: next, layout } : null)}
          />
          {hover && mode === "look" && (
            <div
              role="tooltip"
              className="pointer-events-none absolute z-10 max-w-64 -translate-y-full rounded-lg bg-raised px-3 py-1.5 text-sm shadow-pop"
              style={{ left: Math.min(hover.at.x + 12, 9999), top: hover.at.y - 10 }}
            >
              {hovered ? (
                <>
                  <span className="block truncate">{hovered.title}</span>
                  <span className="block truncate text-xs text-muted">{hovered.artist}</span>
                </>
              ) : (
                <span className="text-muted">…</span>
              )}
            </div>
          )}
        </div>
        {legend && (
          <MapLegend
            label={colourBy === GENRE ? "Genre families" : "Strongest mood"}
            entries={legend}
            picked={isolated}
            onPick={setIsolated}
          />
        )}
        {byOneMood && (
          <p className="flex items-center gap-2 text-xs text-muted">
            Brighter dot, stronger mood:
            {["loose", "regular", "strict"].map((tier, i) => (
              <span key={tier} className="inline-flex items-center gap-1">
                <span className="size-2.5 rounded-full bg-accent" style={{ opacity: [0.4, 0.7, 1][i] }} />
                {tier}
              </span>
            ))}
          </p>
        )}
      </Card>
      <Card aria-live="polite" aria-label="What you picked on the map">
        {/* The margin below leaves room for the title and the first songs, and for the phone's bottom bar. */}
        <div ref={result} className="scroll-mb-72" />
        {forgot && <p className="mb-3 text-sm">{MAP_STALE}</p>}
        {mode === "look" &&
          (picked !== null && pickedSong ? (
            <PickedResult
              key={pickedSong.file_id}
              song={pickedSong}
              backbone={status.backbone}
              family={familyOf(picked)}
              onOpen={() => openSong.mutate(pickedSong.file_id)}
            />
          ) : picked !== null ? (
            <Status kind="loading">Loading the song…</Status>
          ) : (
            <MapHelp mode="look" />
          ))}
        {mode === "area" &&
          (area ? (
            <AreaResult
              area={area}
              x={points.data.x}
              y={points.data.y}
              token={mapToken}
              backbone={backbone}
              family={areaFamily}
              onStale={stale}
            />
          ) : (
            <MapHelp mode="area" />
          ))}
        {mode === "line" &&
          (line?.to ? (
            <LineResult
              line={{ from: line.from, to: line.to }}
              grid={grid}
              x={points.data.x}
              y={points.data.y}
              token={mapToken}
              backbone={backbone}
              onStale={stale}
            />
          ) : (
            <MapHelp mode="line" pending={Boolean(line)} />
          ))}
        {openSong.isError && (
          <Status kind="error" className="mt-2">
            {openSong.error.message}
          </Status>
        )}
      </Card>
      <SongPanel song={open} onClose={() => setOpen(null)} />
    </div>
  );
}

/** Which sound model's map is shown, and how that map was made. Redrawing it with other settings is in Settings. */
function MapDetails({ status, onBackbone }: { status: MapStatus; onBackbone: (value: string | undefined) => void }) {
  return (
    <Advanced id="explore.library-map" title="Sound model and counts">
      <div className="flex flex-col gap-4">
        <Label text="Sound model" className="flex flex-col gap-1 text-sm">
          <Segmented
            label="Sound model the map is drawn from"
            value={status.backbone}
            options={status.backbones}
            onChange={(value) => onBackbone(value === status.default_backbone ? undefined : value)}
            className="flex-wrap"
          />
        </Label>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
          <dt className="text-muted">Layout</dt>
          <dd>{status.algorithm ?? "—"}</dd>
          <dt className="text-muted">Drawn from</dt>
          <dd>{status.built_count != null ? `${formatCount(status.built_count)} songs` : "—"}</dd>
          <dt className="text-muted">Placed since</dt>
          <dd>{status.placed != null ? formatCount(status.placed) : "—"}</dd>
          <dt className="text-muted">Changed / drawn again at</dt>
          <dd>
            {status.changed != null && status.rebuild_at != null
              ? `${formatCount(status.changed)} / ${formatCount(Math.ceil(status.rebuild_at))}`
              : "—"}
          </dd>
        </dl>
        <p className="text-sm text-muted">{LIBRARY_MAP_BUILD}</p>
        <Link className="text-sm text-accent hover:underline" to="/settings?section=indexes&focus=map-layout">
          Change how the map is drawn in Settings
        </Link>
      </div>
    </Advanced>
  );
}

/** Explore's Map tab: the map first, what was picked beside it, a plain explanation, the power tools last. */
export function LibraryMap() {
  const [backbone, setBackbone] = useState<string | undefined>();
  const status = useMapStatus(backbone);
  const build = useMapBuild(status.data);
  return (
    <>
      <p className="text-muted">{LIBRARY_MAP_INTRO}</p>
      {status.isError && <Status kind="error">{status.error.message}</Status>}
      {status.isLoading && <Status kind="loading">Looking for the map…</Status>}
      {status.data && (!status.data.ready || status.data.build.running || status.data.build.error) && (
        <MapBuildState status={status.data} onBuild={() => build.mutate({})} pending={build.isPending} />
      )}
      {status.data?.ready && <MapView status={status.data} backbone={backbone} />}
      {status.data?.ready && (
        <p className="text-sm text-muted">
          {MAP_LOOKS_WRONG}{" "}
          <Link className="text-accent hover:underline" to="/settings?section=indexes&focus=index-map">
            {MAP_REDRAW_LINK}
          </Link>
          .
        </p>
      )}
      <Explain id="explore.library-map-why" title="How to read this map">
        {LIBRARY_MAP_WHY}
        <p className="mt-2">{LIBRARY_MAP_COLOUR}</p>
      </Explain>
      {build.isError && <Status kind="error">{build.error.message}</Status>}
      {status.data && <MapDetails status={status.data} onBackbone={setBackbone} />}
    </>
  );
}
