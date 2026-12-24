/**
 * What the library map needs from the server, shared by Explore's map and Home's live map: its state, its points,
 * and the songs at some of them.
 */
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import type { MapStatus } from "@/lib/indexes";

import { decodeBytes, decodeCoordinates } from "./libraryMap";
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

/** Every point of the map in space. */
export interface SpacePoints extends MapPoints {
  z: Float32Array;
}

export async function fetchMapSpace(): Promise<SpacePoints> {
  const data = unwrap(await api.GET("/api/web/library-map/space", { params: { query: {} } }));
  return {
    token: data.token,
    x: decodeCoordinates(data.x),
    y: decodeCoordinates(data.y),
    z: decodeCoordinates(data.z),
  };
}

/** The mood each song has most of compared with the rest of the library. */
export interface StrongestMoods {
  token: string;
  moods: components["schemas"]["LibraryMapMood"][];
  /** Index into `moods` per point; `NO_MOOD` for a song with no mood score. */
  codes: Uint8Array;
  /** 0 the least pronounced song of the library, 255 the most. */
  strength: Uint8Array;
}

/** nomarr/helpers/constants/library_map.py: NO_MOOD_CODE. */
export const NO_MOOD = 255;

export async function fetchStrongestMoods(backbone?: string): Promise<StrongestMoods> {
  const data = unwrap(
    await api.GET("/api/web/library-map/colours/strongest-mood", { params: { query: { backbone } } }),
  );
  return {
    token: data.token,
    moods: data.moods,
    codes: decodeBytes(data.codes),
    strength: decodeBytes(data.strength),
  };
}

const WHOLE_MAP_TRIES = 3;

/** The points in space and their colours, of one and the same map: read again when it changed between the two. */
export async function fetchWholeMap(): Promise<{ points: SpacePoints; moods: StrongestMoods }> {
  for (let tried = 0; tried < WHOLE_MAP_TRIES; tried++) {
    const [points, moods] = await Promise.all([fetchMapSpace(), fetchStrongestMoods()]);
    if (points.token === moods.token) return { points, moods };
  }
  throw new Error("The map kept changing while it was read. It is read again when the next songs arrive.");
}

/** A point's exact place: the server sends 16-bit coordinates, so equal places compare equal. */
const placeOf = ({ x, y, z }: SpacePoints, i: number) =>
  (Math.round(x[i]! * 65535) * 65536 + Math.round(y[i]! * 65535)) * 65536 + Math.round(z[i]! * 65535);

/**
 * For each point of `now`, which point of `before` it is, or -1 for a song that arrived since. Null when the layout was
 * drawn again, so nothing on it is "new".
 *
 * Told from the dots alone: placing songs never moves an old one, and drawing the map again moves nearly all of them.
 * The token cannot tell, because it changes for both, and new songs sit anywhere in the list, which is in path order.
 */
export function matchPoints(before: SpacePoints, now: SpacePoints): Int32Array | null {
  const places = new Map<number, number[]>();
  for (let i = 0; i < before.x.length; i++) {
    const place = placeOf(before, i);
    const here = places.get(place);
    if (here) here.push(i);
    else places.set(place, [i]);
  }
  const from = Int32Array.from(now.x, (_, i) => places.get(placeOf(now, i))?.shift() ?? -1);
  const kept = from.reduce((n, i) => (i < 0 ? n : n + 1), 0);
  // Songs can be removed too, so a few old dots may be missing; after a redraw almost none are left.
  return kept * 2 < before.x.length ? null : from;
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
