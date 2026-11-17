import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";

export type Song = components["schemas"]["LibraryFileWithTagsResponse"];
export type SongTag = components["schemas"]["FileTagResponse"];
export type MoodExplanation = components["schemas"]["MoodExplanationResponse"];

const PAGE = 50;

/** Library search: plain text, or `a:` artist / `al:` album prefixes. */
export function useSongSearch(text: string, page: number) {
  const query = parseQuery(text);
  return useQuery({
    queryKey: ["songs", "search", query, page],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/library/file/search", {
          params: { query: { ...query, limit: PAGE, offset: page * PAGE } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

export function parseQuery(text: string): { q?: string; artist?: string; album?: string } {
  const out: { q?: string; artist?: string; album?: string } = {};
  const rest: string[] = [];
  for (const part of text.trim().split(/\s+(?=a:|al:)/)) {
    if (part.startsWith("al:")) out.album = part.slice(3).trim();
    else if (part.startsWith("a:")) out.artist = part.slice(2).trim();
    else if (part) rest.push(part);
  }
  if (rest.length) out.q = rest.join(" ");
  return out;
}

export const PAGE_SIZE = PAGE;

export function useMoodExplanation(fileId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ["songs", "moods", fileId],
    enabled: Boolean(fileId) && enabled,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/library/file/{file_id}/mood-explanation", { params: { path: { file_id: fileId! } } }),
      ),
  });
}

export function useBackbones() {
  return useQuery({
    queryKey: ["backbones"],
    queryFn: async () => unwrap(await api.GET("/api/web/vector/backbone")) as { backbones: string[] },
    staleTime: Infinity,
  });
}

/** Similar tracks with their song details, best match first (the seed itself excluded). */
export function useSimilar(fileId: string | undefined, backbone: string | undefined) {
  return useQuery({
    queryKey: ["songs", "similar", fileId, backbone],
    enabled: Boolean(fileId && backbone),
    queryFn: async () => {
      const found = unwrap(
        await api.POST("/api/web/vector/search", { body: { file_id: fileId!, backbone_id: backbone!, limit: 13 } }),
      ).results.filter((result) => result.file_id !== fileId);
      if (!found.length) return [];
      const songs = unwrap(
        await api.POST("/api/web/library/file/by-ids", { body: { file_ids: found.map((result) => result.file_id) } }),
      ).files;
      const byId = new Map(songs.map((song) => [song.file_id, song]));
      return found.flatMap((result) => {
        const song = byId.get(result.file_id);
        return song ? [{ song, score: result.score }] : [];
      });
    },
  });
}

/** Mood values of one tier (or all tiers) carried by a song. */
export function moodsOf(song: Song, tier?: "strict" | "regular" | "loose"): string[] {
  const keys = tier ? [`nom:mood-${tier}`] : ["nom:mood-strict", "nom:mood-regular", "nom:mood-loose"];
  return [...new Set(song.tags.filter((tag) => keys.includes(tag.key)).map((tag) => tag.value))];
}

const SHARE_NAMES: Record<string, string> = {
  "high-pitch-vocal": "High-pitch voice",
  vocals: "Vocals",
  bright: "Bright timbre",
};

/** "x% happy": one share per head (nom:share-<class>), largest first. */
export function sharesOf(song: Song): { slug: string; name: string; percent: number }[] {
  return song.tags
    .filter((tag) => tag.key.startsWith("nom:share-"))
    .map((tag) => {
      const slug = tag.key.slice("nom:share-".length);
      const name = SHARE_NAMES[slug] ?? slug.charAt(0).toUpperCase() + slug.slice(1).replaceAll("-", " ");
      return { slug, name, percent: Number(tag.value) };
    })
    .filter((share) => Number.isFinite(share.percent))
    .sort((a, b) => b.percent - a.percent || a.name.localeCompare(b.name));
}

export function valuesOf(song: Song, key: string): string[] {
  return [...new Set(song.tags.filter((tag) => tag.key === key).map((tag) => tag.value))];
}
