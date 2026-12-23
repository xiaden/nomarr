import { useMutation, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";
import { download } from "./playlists";

/** Bounds the API enforces (nomarr/helpers/constants/song_mix.py); the server refuses anything outside them. */
export const PATH_DEFAULT_LENGTH = 25;
export const PATH_MIN_LENGTH = 3;
export const MIX_MAX_LENGTH = 200;
export const ALCHEMY_DEFAULT_COUNT = 50;
export const ALCHEMY_MAX_SEEDS = 20;
export const ALCHEMY_MIN_WEIGHT = 0.1;
export const ALCHEMY_MAX_WEIGHT = 10;

export type SongMixSong = components["schemas"]["SongMixSong"];
export type SongMixResponse = components["schemas"]["SongMixResponse"];

/** A song a person picked: its locator token and what to call it. */
export interface PickedSong {
  fileId: string;
  title: string;
  artist: string;
}

/** The backbones with a searchable index, and the default one. */
export function useSongMixBackbones() {
  return useQuery({
    queryKey: ["song-mix", "backbones"],
    queryFn: async () => unwrap(await api.GET("/api/web/song-mix/backbones")),
    staleTime: 60_000,
  });
}

export function useMakePath() {
  return useMutation({
    mutationFn: async (body: components["schemas"]["SongPathRequest"]) =>
      unwrap(await api.POST("/api/web/song-mix/path", { body })),
  });
}

export function useMakeAlchemy() {
  return useMutation({
    mutationFn: async (body: components["schemas"]["SongAlchemyRequest"]) =>
      unwrap(await api.POST("/api/web/song-mix/alchemy", { body })),
  });
}

/** Save a made list as an M3U file in the browser (the static-playlist route builds the file). */
export function useDownloadM3u() {
  return useMutation({
    mutationFn: async ({ name, songs }: { name: string; songs: SongMixSong[] }) => {
      const result = unwrap(
        await api.POST("/api/web/navidrome/playlist/static", {
          body: {
            file_ids: songs.flatMap((song) => (song.file_id ? [song.file_id] : [])),
            playlist_name: name,
          },
        }),
      );
      download(`${name}.m3u`, result.m3u_content, "audio/x-mpegurl");
      return result.track_count;
    },
  });
}

/** Clamp a typed weight into the range the API takes; empty or not a number gives 1. */
export function clampWeight(text: string, min = ALCHEMY_MIN_WEIGHT, max = ALCHEMY_MAX_WEIGHT): number {
  const value = Number.parseFloat(text);
  if (!Number.isFinite(value)) return 1;
  return Math.min(max, Math.max(min, value));
}

/** What to do with songs confirmed as seasonal; the server default is "exclude". */
export type SeasonalChoice = NonNullable<components["schemas"]["SongPathRequest"]["seasonal_songs"]>;
export const SEASONAL_DEFAULT: SeasonalChoice = "exclude";

/** Why a typed length is refused, or nothing when it is allowed. */
export function lengthProblem(value: number, min: number, max: number, what: string): string | undefined {
  return value >= min && value <= max ? undefined : `${what} must be from ${min} to ${max}.`;
}

/** "N of M songs" when fewer came back than were asked for, otherwise "N songs". */
export function songCountLabel(count: number, requested?: number): string {
  return requested !== undefined && count < requested ? `${count} of ${requested} songs` : `${count} songs`;
}

/** After a download: how many songs went into the file against how many were sent, when some were left out. */
export function leftOutNote(trackCount: number, sent: number): string | undefined {
  return trackCount < sent ? `${trackCount} of ${sent} songs are in the file; the rest were left out.` : undefined;
}
