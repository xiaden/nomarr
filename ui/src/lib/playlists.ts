import { useMutation, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "./api";

export interface TagStat {
  key: string;
  label: string;
  numeric: boolean;
}

const STANDARD = new Set([
  "artist",
  "artists",
  "album",
  "album_artist",
  "genre",
  "year",
  "date",
  "bpm",
  "composer",
  "label",
  "publisher",
  "title",
]);
const NUMERIC = new Set(["year", "bpm", "date"]);

/** Tags a smart-playlist rule can use: standard tags and Nomarr's nom: tags. */
export function usePlaylistTags() {
  return useQuery({
    queryKey: ["playlists", "tags"],
    queryFn: async () => {
      const stats = unwrap(await api.GET("/api/web/navidrome/preview")).stats as Record<
        string,
        { type: string; short_name?: string }
      >;
      return Object.entries(stats)
        .filter(([key]) => STANDARD.has(key) || key.startsWith("nom:"))
        .map(([key, stat]): TagStat => ({
          key,
          label: key.startsWith("nom:") ? key.slice(4).replace(/-/g, " ") : key.replace(/_/g, " "),
          numeric: NUMERIC.has(key) || stat.type === "float" || stat.type === "integer",
        }))
        .sort((a, b) => a.label.localeCompare(b.label));
    },
    staleTime: 60_000,
  });
}

export function useTagValues(key: string | undefined) {
  return useQuery({
    queryKey: ["playlists", "values", key],
    enabled: Boolean(key),
    queryFn: async () =>
      unwrap(await api.GET("/api/web/navidrome/tag-value", { params: { query: { name: key! } } })).values as string[],
    staleTime: 60_000,
  });
}

export interface Rule {
  id: number;
  tag: string;
  op: string;
  value: string;
}

export const STRING_OPS = ["contains", "notcontains", "=", "!="] as const;
export const NUMBER_OPS = ["=", "!=", ">", "<"] as const;
export const OP_LABELS: Record<string, string> = {
  contains: "contains",
  notcontains: "doesn't contain",
  "=": "is",
  "!=": "isn't",
  ">": "above",
  "<": "below",
};

function quote(value: string): string {
  // "and" and "or" join rules, so as a value they need quotes.
  return /^(?!(and|or)$)[\w.-]+$/i.test(value) ? value : `"${value.replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
}

/** Build the smart-playlist query string the backend parses: `tag:KEY OP VALUE [AND|OR] …`. */
export function buildQuery(rules: Rule[], match: "all" | "any"): string {
  return rules
    .filter((rule) => rule.tag && rule.value.trim())
    .map((rule) => `tag:${rule.tag} ${rule.op} ${quote(rule.value.trim())}`)
    .join(match === "all" ? " AND " : " OR ");
}

export function usePreview(query: string) {
  return useQuery({
    queryKey: ["playlists", "preview", query],
    enabled: query.length > 0,
    queryFn: async () =>
      unwrap(await api.POST("/api/web/navidrome/playlist/preview", { body: { query, preview_limit: 10 } })),
  });
}

export function useGenerate() {
  return useMutation({
    mutationFn: async (body: {
      query: string;
      playlist_name: string;
      comment?: string;
      limit?: number;
      sort?: string;
    }) => unwrap(await api.POST("/api/web/navidrome/playlist/generate", { body })).playlist_structure,
  });
}

/** Save text as a file in the browser. */
export function download(name: string, text: string, type = "text/plain"): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
