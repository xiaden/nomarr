/**
 * What the library map needs from the server, shared by Explore's map and Home's live map: its state, its points,
 * and the songs at some of them.
 */
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import type { MapStatus } from "@/lib/indexes";

import { decodeCoordinates } from "./libraryMap";
import { chunk } from "./mapPick";

export type MapSong = components["schemas"]["LibraryMapSong"];

/** Songs a map needs before one is drawn (nomarr/helpers/constants/library_map.py: MIN_SONGS_FOR_MAP). */
export const MIN_SONGS_FOR_MAP = 3;

/** Most points one request for titles may name (LIBRARY_MAP_DETAILS_MAX). */
export const MAP_SONGS_PER_REQUEST = 200;

/** Every point of one map revision. */
export interface MapPoints {
  /** Names this exact set of points: "<revision>-<count>". */
  token: string;
  x: Float32Array;
  y: Float32Array;
}

export async function fetchMapPoints(backbone?: string): Promise<MapPoints> {
  const data = unwrap(await api.GET("/api/web/library-map/points", { params: { query: { backbone } } }));
  return { token: data.token, x: decodeCoordinates(data.x), y: decodeCoordinates(data.y) };
}

/** A point's exact place: the server sends 16-bit coordinates, so equal places compare equal. */
const placeOf = (points: MapPoints, i: number) =>
  Math.round(points.x[i]! * 65535) * 65536 + Math.round(points.y[i]! * 65535);

/**
 * The points as they are now, with the songs that arrived since `before` last, and how many those are. Null when the
 * layout was drawn again, so nothing on it is "new".
 *
 * Told from the dots alone: placing songs never moves an old one, and drawing the map again moves nearly all of them.
 * The token cannot tell, because it changes for both, and new songs sit anywhere in the list, which is in path order.
 */
export function withArrivalsLast(before: MapPoints, now: MapPoints): { points: MapPoints; arrived: number } | null {
  const places = new Map<number, number>();
  for (let i = 0; i < before.x.length; i++) {
    const place = placeOf(before, i);
    places.set(place, (places.get(place) ?? 0) + 1);
  }
  const old: number[] = [];
  const fresh: number[] = [];
  for (let i = 0; i < now.x.length; i++) {
    const place = placeOf(now, i);
    const left = places.get(place) ?? 0;
    if (left > 0) places.set(place, left - 1);
    (left > 0 ? old : fresh).push(i);
  }
  // Songs can be removed too, so a few old dots may be missing; after a redraw almost none are left.
  if (old.length * 2 < before.x.length) return null;
  const order = [...old, ...fresh];
  return {
    points: {
      token: now.token,
      x: Float32Array.from(order, (i) => now.x[i]!),
      y: Float32Array.from(order, (i) => now.y[i]!),
    },
    arrived: fresh.length,
  };
}

/** How long to wait before reading the points again: nothing when long enough has passed, else the rest of the gap. */
export function pointsFetchDelay(now: number, lastFetch: number | null, minGapMs: number): number {
  return lastFetch === null ? 0 : Math.max(0, lastFetch + minGapMs - now);
}

/** The map changed since the points were read (the server answered 409), so the indices name other songs now. */
export class StaleMapError extends Error {
  constructor() {
    super("The map changed. Reading it again.");
  }
}

/** The songs at these points, in as many requests as it takes (a request names at most 200). */
export async function fetchMapSongs(
  token: string,
  indices: readonly number[],
  backbone?: string,
): Promise<Map<number, MapSong>> {
  const out = new Map<number, MapSong>();
  for (const part of chunk(indices, MAP_SONGS_PER_REQUEST)) {
    const result = await api.POST("/api/web/library-map/songs", { body: { token, indices: part, backbone } });
    if (result.response.status === 409) throw new StaleMapError();
    for (const song of unwrap(result).songs) out.set(song.index, song);
  }
  return out;
}

/** What Home's map card shows: nothing yet, being built, failed with no map to fall back on, or a map to draw. */
export type MapCardState = "loading" | "none" | "building" | "failed" | "ready";

export function mapCardState(status: MapStatus | undefined): MapCardState {
  if (!status) return "loading";
  if (status.ready) return "ready";
  if (status.build.running) return "building";
  return status.build.error ? "failed" : "none";
}

/** How often the light status call is made: often while something runs, slowly otherwise. */
export const LIVE_STATUS_BUSY_MS = 3000;
export const LIVE_STATUS_IDLE_MS = 15_000;
/** The points are read again at most this often, however fast songs arrive. */
export const LIVE_POINTS_MIN_GAP_MS = 10_000;
