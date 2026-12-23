import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Minus, Plus, Scan } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { LIBRARY_MAP_BUILD, LIBRARY_MAP_COLOUR, LIBRARY_MAP_INTRO, LIBRARY_MAP_WHY } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { formatCount } from "@/lib/format";
import { type Song, songLabel, toPlayable } from "@/lib/songs";
import { token } from "@/lib/cn";
import { useThemeVersion } from "@/lib/theme";
import { Button, IconButton } from "@/ui/Button";
import { Card } from "@/ui/Card";
import { Input, Label, Select } from "@/ui/Field";
import { IndexState } from "@/ui/IndexState";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { Segmented } from "@/ui/Segmented";
import { Status } from "@/ui/Status";

import {
  FAMILY_COLOURS,
  PointGrid,
  TIER_ALPHA,
  type View,
  decodeBytes,
  decodeCoordinates,
  fitView,
  panBy,
  toMap,
  toScreen,
  zoomAt,
} from "./libraryMap";
import { SongPanel } from "./SongPanel";

type MapStatus = components["schemas"]["LibraryMapStatus"];
type MapSong = components["schemas"]["LibraryMapSong"];

/** Zoom per wheel delta unit: exp(-delta * rate). */
const WHEEL_ZOOM_RATE = 0.0015;
const HOVER_RADIUS_PX = 9;
const MIX_SIZE = 25;
const GENRE = "genre";

/** Dot size in CSS pixels: small when the whole library is in view, larger as you zoom in. */
function dotSize(zoom: number): number {
  return Math.min(7, 2 + Math.log2(Math.max(1, zoom)) * 0.7);
}

function useMapStatus(backbone: string | undefined) {
  return useQuery({
    queryKey: ["library-map", "status", backbone],
    queryFn: async () => unwrap(await api.GET("/api/web/library-map/status", { params: { query: { backbone } } })),
    // Keep asking while something runs (progress) or the map is not there yet (it starts building by itself).
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      return data.build.running || !data.ready || (data.waiting ?? 0) > 0 ? 2000 : false;
    },
  });
}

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

/** The canvas: every point at once, zoom and pan, hover and click. Draws only; what to show comes from props. */
function MapCanvas({
  x,
  y,
  colourOf,
  dimmed,
  selected,
  onHover,
  onPick,
}: {
  x: Float32Array;
  y: Float32Array;
  /** Colour index per point (into `palette`), drawn grouped by colour. */
  colourOf: Uint8Array;
  dimmed: Uint8Array;
  selected: number | null;
  onHover: (index: number | null, at: { x: number; y: number } | null) => void;
  onPick: (index: number) => void;
}) {
  const theme = useThemeVersion();
  const host = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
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
  const drag = useRef<{ pointers: Map<number, { x: number; y: number }>; moved: boolean; pinch: number }>({
    pointers: new Map(),
    moved: false,
    pinch: 0,
  });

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

  // One redraw per change: never a running loop.
  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (!element || !context) return;
    const ratio = window.devicePixelRatio || 1;
    // Setting a canvas's size reallocates it, so only when the size or pixel ratio changed.
    const width = Math.round(size.width * ratio);
    const height = Math.round(size.height * ratio);
    if (element.width !== width) element.width = width;
    if (element.height !== height) element.height = height;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, size.width, size.height);
    const accent = token("accent");
    const palette = [...FAMILY_COLOURS];
    const side = dotSize(view.scale / base.scale);
    const [x0, y0] = toMap(view, size.width, size.height, -side, -side);
    const [x1, y1] = toMap(view, size.width, size.height, size.width + side, size.height + side);
    const draw = (pass: "back" | "front") => {
      const groups = new Map<number, number[]>();
      for (let i = 0; i < x.length; i++) {
        const px = x[i]!;
        const py = y[i]!;
        if (px < x0 || px > x1 || py < y0 || py > y1) continue;
        if ((dimmed[i] === 1) !== (pass === "back")) continue;
        const key = colourOf[i]!;
        const list = groups.get(key);
        if (list) list.push(i);
        else groups.set(key, [i]);
      }
      for (const [key, list] of groups) {
        context.globalAlpha = pass === "back" ? 0.16 : key >= 100 ? TIER_ALPHA[key - 100]! : 0.85;
        context.fillStyle = key >= 100 ? accent : (palette[key] ?? token("muted"));
        for (const i of list) {
          const [sx, sy] = toScreen(view, size.width, size.height, x[i]!, y[i]!);
          context.fillRect(sx - side / 2, sy - side / 2, side, side);
        }
      }
    };
    draw("back");
    draw("front");
    context.globalAlpha = 1;
    if (selected !== null) {
      const [sx, sy] = toScreen(view, size.width, size.height, x[selected]!, y[selected]!);
      context.strokeStyle = token("text");
      context.lineWidth = 2;
      context.beginPath();
      context.arc(sx, sy, side + 5, 0, Math.PI * 2);
      context.stroke();
    }
  }, [x, y, colourOf, dimmed, selected, view, size, base, theme]);

  const point = useCallback((event: { clientX: number; clientY: number }) => {
    const rect = canvas.current!.getBoundingClientRect();
    return { x: event.clientX - rect.left, y: event.clientY - rect.top };
  }, []);

  const lookup = (sx: number, sy: number) => {
    const [mx, my] = toMap(view, size.width, size.height, sx, sy);
    const found = grid.nearest(mx, my, HOVER_RADIUS_PX / view.scale, (i) => dimmed[i] === 1);
    return found >= 0 ? found : null;
  };

  // The wheel zooms the map and must not also scroll the page: React's wheel handler is passive and
  // cannot prevent that, so the listener is added directly.
  useEffect(() => {
    const element = canvas.current;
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

  return (
    <div ref={host} className="relative">
      <canvas
        ref={canvas}
        role="img"
        aria-label="Map of your library: songs that sound alike sit close together"
        style={{ width: size.width, height: size.height, touchAction: "none" }}
        className="w-full cursor-grab rounded-card bg-surface active:cursor-grabbing"
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          const state = drag.current;
          state.pointers.set(event.pointerId, point(event.nativeEvent));
          state.moved = false;
          state.pinch = 0;
        }}
        onPointerMove={(event) => {
          const state = drag.current;
          const here = point(event.nativeEvent);
          const before = state.pointers.get(event.pointerId);
          if (!before) {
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
            return;
          }
          const dx = here.x - before.x;
          const dy = here.y - before.y;
          if (Math.abs(dx) + Math.abs(dy) > 0) {
            if (state.moved || Math.hypot(dx, dy) > 3) {
              state.moved = true;
              setView((current) => panBy(current, base, dx, dy));
              state.pointers.set(event.pointerId, here);
              onHover(null, null);
            }
          }
        }}
        onPointerUp={(event) => {
          const state = drag.current;
          const here = point(event.nativeEvent);
          const wasClick = state.pointers.has(event.pointerId) && !state.moved && state.pointers.size === 1;
          state.pointers.delete(event.pointerId);
          state.pinch = 0;
          if (wasClick) {
            const found = lookup(here.x, here.y);
            if (found !== null) onPick(found);
          }
        }}
        onPointerCancel={(event) => drag.current.pointers.delete(event.pointerId)}
        onPointerLeave={() => onHover(null, null)}
      />
      <div className="absolute right-3 top-3 flex flex-col gap-1">
        <IconButton label="Zoom in" onClick={() => zoom(1.6)}>
          <Plus className="size-4" />
        </IconButton>
        <IconButton label="Zoom out" onClick={() => zoom(1 / 1.6)}>
          <Minus className="size-4" />
        </IconButton>
        <IconButton label="Show the whole map" onClick={() => setView(base)}>
          <Scan className="size-4" />
        </IconButton>
      </div>
    </div>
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

/** The song under a clicked point: open it, or start a mix of what sounds like it. */
function Picked({ song, backbone, onOpen }: { song: MapSong; backbone: string | undefined; onOpen: () => void }) {
  const [asked, setAsked] = useState(false);
  const mix = useQuery({
    queryKey: ["library-map", "mix", song.file_id, backbone],
    enabled: asked,
    queryFn: async () => {
      const found = unwrap(
        await api.POST("/api/web/vector/search", {
          body: { file_id: song.file_id, backbone_id: backbone ?? "", limit: MIX_SIZE + 1 },
        }),
      ).results.filter((result) => result.file_id !== song.file_id);
      if (!found.length) return [];
      const songs = unwrap(
        await api.POST("/api/web/library/file/by-ids", { body: { file_ids: found.map((result) => result.file_id) } }),
      ).files;
      const byId = new Map(songs.map((one) => [one.file_id, one]));
      return found.flatMap((result) => {
        const one = byId.get(result.file_id);
        return one ? [{ song: one, score: result.score }] : [];
      });
    },
  });
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-start gap-2">
        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{song.title}</p>
          <p className="truncate text-sm text-muted">{[song.artist, song.album].filter(Boolean).join(" · ")}</p>
        </div>
        <Button size="sm" onClick={onOpen}>
          Open song
        </Button>
        <Button size="sm" tone="primary" onClick={() => setAsked(true)} disabled={asked && mix.isLoading}>
          Start a mix from here
        </Button>
      </div>
      {mix.isLoading && <Status kind="loading">Finding songs that sound like this…</Status>}
      {mix.isError && <Status kind="error">{mix.error.message}</Status>}
      {mix.data && (
        <ol className="flex flex-col gap-1 text-sm">
          {mix.data.map(({ song: other, score }, i) => (
            <li key={other.file_id} className="flex items-center gap-2">
              <span className="w-6 text-right text-muted tabular-nums">{i + 1}</span>
              <PlayButton song={toPlayable(other)} />
              <span className="min-w-0 flex-1 truncate">
                {songLabel(other)} <span className="text-muted">· {other.artist}</span>
              </span>
              <span className="text-xs tabular-nums text-accent">{score.toFixed(3)}</span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function MapView({ status, backbone }: { status: MapStatus; backbone: string | undefined }) {
  const queryClient = useQueryClient();
  const points = useQuery({
    queryKey: ["library-map", "points", status.backbone, status.built_at_ms, status.songs],
    queryFn: async () => {
      const data = unwrap(await api.GET("/api/web/library-map/points", { params: { query: { backbone } } }));
      return { token: data.token, x: decodeCoordinates(data.x), y: decodeCoordinates(data.y) };
    },
    staleTime: Infinity,
  });
  const [colourBy, setColourBy] = useState<string>(GENRE);
  const moods = useQuery({
    queryKey: ["library-map", "moods", status.backbone, status.built_at_ms],
    queryFn: async () => unwrap(await api.GET("/api/web/library-map/moods", { params: { query: { backbone } } })).moods,
    staleTime: 60_000,
  });
  const genre = useQuery({
    queryKey: ["library-map", "genre", status.backbone, points.data?.token],
    enabled: colourBy === GENRE && Boolean(points.data),
    queryFn: async () => {
      const data = unwrap(await api.GET("/api/web/library-map/colours/genre", { params: { query: { backbone } } }));
      return { token: data.token, families: data.families, codes: decodeBytes(data.codes) };
    },
    staleTime: 60_000,
  });
  const mood = useQuery({
    queryKey: ["library-map", "mood", colourBy, status.backbone, points.data?.token],
    enabled: colourBy !== GENRE && Boolean(points.data),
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
  const moodData = mood.data && mood.data.token === drawn ? mood.data : undefined;
  const behind =
    drawn !== undefined &&
    ((genre.data !== undefined && genre.data.token !== drawn) ||
      (mood.data !== undefined && mood.data.token !== drawn));
  useEffect(() => {
    if (behind) void queryClient.invalidateQueries({ queryKey: ["library-map", "points"] });
  }, [behind, queryClient]);

  const count = points.data?.x.length ?? 0;
  const none = useMemo(() => new Uint8Array(count), [count]);
  const colours = useMemo(() => {
    if (colourBy === GENRE) return genreData?.codes ?? none;
    // Mood tiers become 100+tier so the canvas draws them in the accent colour at the tier's strength.
    return moodData ? Uint8Array.from(moodData.tiers, (tier) => 100 + tier) : none;
  }, [colourBy, genreData, moodData, none]);
  const dimmed = useMemo(() => {
    const out = new Uint8Array(count);
    if (colourBy === GENRE) {
      if (isolated !== null && genreData)
        for (let i = 0; i < count; i++) out[i] = genreData.codes[i] === isolated ? 0 : 1;
    } else if (moodData) {
      for (let i = 0; i < count; i++) out[i] = moodData.tiers[i] === 0 ? 1 : 0;
    }
    return out;
  }, [colourBy, isolated, genreData, moodData, count]);

  // A rebuilt or extended map renumbers its points: a pick or hover made on an older one names another song.
  const mapToken = points.data?.token;
  const [hoverAt, setHover] = useState<{ index: number; at: { x: number; y: number }; map?: string } | null>(null);
  const [pickedAt, setPicked] = useState<{ index: number; map?: string } | null>(null);
  const hover = hoverAt?.map === mapToken ? hoverAt : null;
  const picked = pickedAt && pickedAt.map === mapToken ? pickedAt.index : null;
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

  const openSong = useMutation({
    mutationFn: async (fileId: string) =>
      unwrap(await api.POST("/api/web/library/file/by-ids", { body: { file_ids: [fileId] } })).files[0] ?? null,
    onSuccess: (song) => setOpen(song),
  });

  if (points.isError) return <Status kind="error">{points.error.message}</Status>;
  if (!points.data) return <Status kind="loading">Loading the map…</Status>;
  const hovered = songs.get(hover?.index ?? null);
  const pickedSong = songs.get(picked);
  const legend = colourBy === GENRE ? genre.data?.families : undefined;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Label text="Colour by" className="flex items-center gap-2 text-sm">
          <Select
            className="w-48"
            value={colourBy}
            onChange={(event) => {
              setColourBy(event.target.value);
              setIsolated(null);
            }}
          >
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
          {colourBy !== GENRE && mood.data ? ` · ${formatCount(mood.data.carriers)} carry this mood` : ""}
        </span>
      </div>
      <div className="relative">
        <MapCanvas
          x={points.data.x}
          y={points.data.y}
          colourOf={colours}
          dimmed={dimmed}
          selected={picked}
          onHover={(index, at) => setHover(index === null || at === null ? null : { index, at, map: mapToken })}
          onPick={(index) => setPicked({ index, map: mapToken })}
        />
        {hover && (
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
        <ul className="flex flex-wrap gap-1.5" aria-label="Genre families">
          {legend
            .map((family, code) => ({ family, code }))
            .filter(({ family }) => family.count > 0)
            .map(({ family, code }) => (
              <li key={family.name}>
                <button
                  type="button"
                  aria-pressed={isolated === code}
                  onClick={() => setIsolated(isolated === code ? null : code)}
                  className="inline-flex min-h-7 items-center gap-1.5 rounded-full bg-raised px-2.5 text-xs text-muted transition-colors duration-fast hover:text-text aria-pressed:text-text aria-pressed:outline aria-pressed:outline-1 aria-pressed:outline-edge"
                >
                  <span
                    className="size-2.5 rounded-full"
                    style={{ background: FAMILY_COLOURS[code] ?? token("muted") }}
                  />
                  {family.name} · {formatCount(family.count)}
                </button>
              </li>
            ))}
        </ul>
      )}
      {colourBy !== GENRE && (
        <p className="flex items-center gap-2 text-xs text-muted">
          Brighter dot, stronger tier:
          {["loose", "regular", "strict"].map((tier, i) => (
            <span key={tier} className="inline-flex items-center gap-1">
              <span className="size-2.5 rounded-full bg-accent" style={{ opacity: TIER_ALPHA[i + 1] }} />
              {tier}
            </span>
          ))}
        </p>
      )}
      {picked !== null && (
        <>
          {pickedSong ? (
            <Picked
              key={pickedSong.file_id}
              song={pickedSong}
              backbone={status.backbone}
              onOpen={() => openSong.mutate(pickedSong.file_id)}
            />
          ) : (
            <Status kind="loading">Loading the song…</Status>
          )}
          {openSong.isError && <Status kind="error">{openSong.error.message}</Status>}
        </>
      )}
      <SongPanel song={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function Tools({
  status,
  backbone,
  onBackbone,
}: {
  status: MapStatus;
  backbone: string | undefined;
  onBackbone: (value: string | undefined) => void;
}) {
  const queryClient = useQueryClient();
  const [algorithm, setAlgorithm] = useState(status.default_algorithm);
  const [clip, setClip] = useState("");
  const build = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/library-map/build", {
          body: { backbone: backbone ?? status.backbone, algorithm, edge_clip: clip === "" ? null : Number(clip) },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["library-map", "status"] }),
  });
  const clipValid = clip === "" || (Number(clip) >= 0 && Number(clip) <= 0.2);
  return (
    <Advanced id="explore.library-map" title="Library map">
      <div className="flex flex-col gap-4">
        <Label text="Which model listens" className="flex flex-col gap-1 text-sm">
          <Segmented
            label="Backbone the map is built from"
            value={status.backbone}
            options={status.backbones}
            onChange={(value) => onBackbone(value === status.default_backbone ? undefined : value)}
            className="flex-wrap"
          />
        </Label>
        <MapBuildState status={status} onBuild={() => build.mutate()} pending={build.isPending} />
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
          <dt className="text-muted">Layout</dt>
          <dd>{status.algorithm ?? "—"}</dd>
          <dt className="text-muted">Built on</dt>
          <dd>{status.built_count != null ? `${formatCount(status.built_count)} songs` : "—"}</dd>
          <dt className="text-muted">Placed since</dt>
          <dd>{status.placed != null ? formatCount(status.placed) : "—"}</dd>
          <dt className="text-muted">Changed / rebuilds at</dt>
          <dd>
            {status.changed != null && status.rebuild_at != null
              ? `${formatCount(status.changed)} / ${formatCount(Math.ceil(status.rebuild_at))}`
              : "—"}
          </dd>
        </dl>
        <div className="flex flex-wrap items-end gap-3">
          <Label text="Layout" className="flex flex-col gap-1 text-sm">
            <Select value={algorithm} onChange={(event) => setAlgorithm(event.target.value)}>
              {status.algorithms.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </Select>
          </Label>
          <Label text="Edge clip (0 to 0.2)" className="flex flex-col gap-1 text-sm">
            <Input
              inputMode="decimal"
              className="w-28"
              placeholder="default"
              value={clip}
              aria-invalid={!clipValid}
              onChange={(event) => setClip(event.target.value)}
            />
          </Label>
          <Button
            size="sm"
            disabled={!clipValid || build.isPending || status.build.running}
            onClick={() => build.mutate()}
          >
            Rebuild with these settings
          </Button>
        </div>
        {build.isError && <Status kind="error">{build.error.message}</Status>}
        <p className="text-xs text-muted">{LIBRARY_MAP_BUILD}</p>
        <p className="text-xs text-muted">{LIBRARY_MAP_COLOUR}</p>
      </div>
    </Advanced>
  );
}

/** Explore's Library map tab: the map first, a plain explanation next, the power tools last. */
export function LibraryMap() {
  const [backbone, setBackbone] = useState<string | undefined>();
  const status = useMapStatus(backbone);
  return (
    <>
      <p className="text-muted">{LIBRARY_MAP_INTRO}</p>
      {status.isError && <Status kind="error">{status.error.message}</Status>}
      {status.isLoading && <Status kind="loading">Looking for the map…</Status>}
      {status.data && (!status.data.ready || status.data.build.running || status.data.build.error) && (
        <MapBuildState status={status.data} />
      )}
      {status.data?.ready && <MapView status={status.data} backbone={backbone} />}
      <Explain id="explore.library-map-why" title="How to read this map">
        {LIBRARY_MAP_WHY}
      </Explain>
      {status.data && <Tools status={status.data} backbone={backbone} onBackbone={setBackbone} />}
    </>
  );
}
