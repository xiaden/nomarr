import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { PlayableSong } from "./player";
import type { components } from "./api-schema";

export type Song = components["schemas"]["LibraryFileWithTagsResponse"];
export type SongTag = components["schemas"]["FileTagResponse"];
export type MoodExplanation = components["schemas"]["MoodExplanationResponse"];

const PAGE = 50;

/**
 * Keep the previous page on screen while another page of the same search loads, never the
 * previous text's songs: they would sit under the new text and could be acted on.
 */
export function keepSameSearch<T>(
  previous: T | undefined,
  previousKey: readonly unknown[] | undefined,
  key: readonly unknown[],
) {
  return previousKey && JSON.stringify(previousKey[2]) === JSON.stringify(key[2]) ? previous : undefined;
}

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
    placeholderData: (previous, previousQuery) =>
      keepSameSearch(previous, previousQuery?.queryKey, ["songs", "search", query, page]),
  });
}

/** `a:ajr old` is artist ajr and the words "old"; a value of several words is quoted: `a:"two words"`
 * (the closing quote may be missing, as it is while typing). */
export function parseQuery(text: string): { q?: string; artist?: string; album?: string } {
  const out: { q?: string; artist?: string; album?: string } = {};
  const rest: string[] = [];
  for (const [word, prefix, quoted, plain] of text.matchAll(/(?<!\S)(al?):(?:"([^"]*)"?|(\S*))|\S+/g)) {
    if (!prefix) rest.push(word);
    else out[prefix === "al" ? "album" : "artist"] = (quoted ?? plain).trim();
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

/** Similar tracks with their song details, best match first (the seed itself excluded; one more is asked for to make room). */
export function useSimilar(fileId: string | undefined, backbone: string | undefined, limit = 13) {
  return useQuery({
    queryKey: ["songs", "similar", fileId, backbone, limit],
    enabled: Boolean(fileId && backbone),
    queryFn: async () => {
      const found = unwrap(
        await api.POST("/api/web/vector/search", { body: { file_id: fileId!, backbone_id: backbone!, limit } }),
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

export function valuesOf(song: Song, key: string): string[] {
  return [...new Set(song.tags.filter((tag) => tag.key === key).map((tag) => tag.value))];
}

/** What to call a song: its title, or the file name when it has none. */
export function songLabel(song: { title?: string | null; path: string }): string {
  return song.title || song.path.split("/").pop() || "";
}

/** A library song as the player wants it. */
export function toPlayable(song: {
  file_id: string;
  title?: string | null;
  path: string;
  artist?: string | null;
}): PlayableSong {
  return { fileId: song.file_id, title: songLabel(song), artist: song.artist };
}

/** Songs by their ids, as a map; ids not in the library are left out. Used to name songs a link or a list carries only as ids. */
export function useSongsByIds(fileIds: readonly string[]) {
  return useQuery({
    queryKey: ["songs", "by-ids", fileIds],
    enabled: fileIds.length > 0,
    queryFn: async () => {
      const songs = unwrap(await api.POST("/api/web/library/file/by-ids", { body: { file_ids: [...fileIds] } })).files;
      return new Map(songs.map((song) => [song.file_id, song]));
    },
    staleTime: 60_000,
  });
}
