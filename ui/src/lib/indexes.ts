import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";
import { textSearchState, useTextSearchStatus, useTextSearchWork } from "./textSearch";

/** Where an index stands, in words a person reads: built and current, being built, missing, or failed. */
export type IndexTone = "current" | "building" | "missing" | "error";

export interface IndexRow {
  /** Stable key, also the anchor Settings search scrolls to. */
  id: string;
  title: string;
  /** What the index is used for, when it was made, or what is wrong. */
  detail: string;
  tone: IndexTone;
  progress?: { done: number; total: number };
  rebuild: () => void;
  pending: boolean;
  error?: Error | null;
  /** The button's text; "Rebuild" unless the work is only to catch up. */
  label?: string;
  /** Rebuilding is slow or makes search slower meanwhile: ask first. */
  confirm?: { title: string; body: string };
}

export type MapStatus = components["schemas"]["LibraryMapStatus"];

const MAP_KEY = ["library-map", "status"] as const;

/** Whether the map is still being made or a build or placement is running, so the state is worth asking about often. */
export function mapIsBusy(status: MapStatus | undefined): boolean {
  return Boolean(status && (status.build.running || !status.ready || (status.waiting ?? 0) > 0));
}

/** The library map's status; the optional backbone is the map being looked at, as in Explore. */
export function useMapStatus(backbone?: string) {
  return useQuery({
    queryKey: [...MAP_KEY, backbone],
    queryFn: async () => unwrap(await api.GET("/api/web/library-map/status", { params: { query: { backbone } } })),
    // Keep asking while something runs (progress) or the map is not there yet (it starts building by itself).
    refetchInterval: (query) => (mapIsBusy(query.state.data) ? 2000 : false),
  });
}

/** Rebuild the library map, with the layout settings given (or the defaults). */
export function useMapBuild(status: MapStatus | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (options: { backbone?: string; algorithm?: string; edge_clip?: number | null } = {}) =>
      unwrap(
        await api.POST("/api/web/library-map/build", {
          body: {
            backbone: options.backbone ?? status?.backbone,
            algorithm: options.algorithm ?? status?.default_algorithm,
            edge_clip: options.edge_clip ?? null,
          },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: MAP_KEY }),
  });
}

/** The row of a status with the fields most indexes share. */
function simple(status: {
  ready: boolean;
  building?: boolean;
  error?: string | null;
  done?: number | null;
  total?: number | null;
}): { tone: IndexTone; progress?: { done: number; total: number } } {
  if (status.building) return { tone: "building", progress: { done: status.done ?? 0, total: status.total ?? 0 } };
  if (status.error) return { tone: "error" };
  return { tone: status.ready ? "current" : "missing" };
}

/**
 * Every search index in one list, each with its state and a Rebuild. They were spread over Explore, Playlists,
 * Curate and Research; each still builds itself, and this is where one is rebuilt by hand when its results look wrong.
 */
export function useIndexes(copy: Record<string, { title: string; help: string }>) {
  const queryClient = useQueryClient();
  const map = useMapStatus();
  const mapBuild = useMapBuild(map.data);
  const moodMix = useQuery({
    queryKey: ["mood-mix", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/mood-mix/status")),
    refetchInterval: (query) => (query.state.data?.building || query.state.data?.ready === false ? 2000 : false),
  });
  const moodMixBuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/mood-mix/rebuild")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["mood-mix", "status"] }),
  });
  const sound = useQuery({
    queryKey: ["curate", "sound", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/genre-sound/status")),
    refetchInterval: (query) =>
      query.state.data?.building || query.state.data?.stale || query.state.data?.ready === false ? 2000 : false,
  });
  const soundBuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/genre-sound/rebuild")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["curate", "sound"] }),
  });
  const compare = useQuery({
    queryKey: ["research", "compare"],
    queryFn: async () => unwrap(await api.GET("/api/web/research/compare")),
    refetchInterval: (query) => (query.state.data?.index.build.running ? 2000 : false),
  });
  const compareBuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/compare/index")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research", "compare"] }),
  });
  const moods = useQuery({
    queryKey: ["research", "moods"],
    queryFn: async () => unwrap(await api.GET("/api/web/research/moods")),
    refetchInterval: (query) => (query.state.data?.index.build.running ? 2000 : false),
  });
  const moodsBuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/moods/index")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research", "moods"] }),
  });
  const vectors = useQuery({
    queryKey: ["research", "vectors"],
    queryFn: async () => unwrap(await api.GET("/api/web/vector/stats")).stats,
  });
  const vectorsDone = () => void queryClient.invalidateQueries({ queryKey: ["research", "vectors"] });
  const vectorRebuild = useMutation({
    mutationFn: async (backbone_id: string) =>
      unwrap(await api.POST("/api/web/vector/rebuild-index", { body: { backbone_id } })),
    onSuccess: vectorsDone,
  });
  const vectorPromote = useMutation({
    mutationFn: async (backbone_id: string) =>
      unwrap(await api.POST("/api/web/vector/promote", { body: { backbone_id } })),
    onSuccess: vectorsDone,
  });
  const search = useTextSearchStatus();
  const searchWork = useTextSearchWork();

  const rows: IndexRow[] = [];
  const text = (id: string) => copy[id];

  if (map.data) {
    const m = map.data;
    rows.push({
      id: "map",
      title: text("map").title,
      detail: m.build.error
        ? `Building failed: ${m.build.error}`
        : m.ready
          ? `Placed ${(m.songs ?? 0).toLocaleString()} songs.${(m.waiting ?? 0) > 0 ? ` ${(m.waiting ?? 0).toLocaleString()} are waiting to be placed.` : ""}`
          : text("map").help,
      ...simple({
        ready: m.ready,
        building: m.build.running,
        error: m.build.error,
        done: m.build.done,
        total: m.build.total,
      }),
      rebuild: () => mapBuild.mutate({}),
      pending: mapBuild.isPending,
      error: mapBuild.error,
    });
  }
  if (moodMix.data) {
    const s = moodMix.data;
    rows.push({
      id: "mood",
      title: text("mood").title,
      detail: s.error ? `Building failed: ${s.error}` : text("mood").help,
      ...simple({ ready: s.ready, building: s.building, error: s.error, done: s.done, total: s.total }),
      rebuild: () => moodMixBuild.mutate(),
      pending: moodMixBuild.isPending,
      error: moodMixBuild.error,
    });
  }
  if (sound.data) {
    const s = sound.data;
    rows.push({
      id: "sound",
      title: text("sound").title,
      detail: s.error ? `Building failed: ${s.error}` : text("sound").help,
      ...simple({ ready: s.ready, building: s.building, error: s.error, done: s.done, total: s.total }),
      rebuild: () => soundBuild.mutate(),
      pending: soundBuild.isPending,
      error: soundBuild.error,
    });
  }
  if (compare.data) {
    const { backbones, build } = compare.data.index;
    rows.push({
      id: "sections",
      title: text("sections").title,
      detail: build.error ? `Building failed: ${build.error}` : text("sections").help,
      ...simple({
        ready: backbones.length > 0 && backbones.every((b) => b.ready),
        building: build.running,
        error: build.error,
        done: build.done,
        total: build.total,
      }),
      rebuild: () => compareBuild.mutate(),
      pending: compareBuild.isPending,
      error: compareBuild.error,
    });
  }
  if (moods.data) {
    const { ready, build } = moods.data.index;
    rows.push({
      id: "subspaces",
      title: text("subspaces").title,
      detail: build.error ? `Building failed: ${build.error}` : text("subspaces").help,
      ...simple({ ready, building: build.running, error: build.error, done: build.done, total: build.total }),
      rebuild: () => moodsBuild.mutate(),
      pending: moodsBuild.isPending,
      error: moodsBuild.error,
    });
  }
  for (const row of vectors.data ?? []) {
    // The vibe model only answers text search; the others answer the "sounds like this" features.
    const use = text(row.backbone_id === "vibe" ? "vibeVectors" : "vectors");
    rows.push({
      id: `${row.backbone_id === "vibe" ? "vibeVectors" : "vectors"}-${row.backbone_id}`,
      title: row.backbone_id === "vibe" ? use.title : `${use.title}, ${row.backbone_id}`,
      detail: use.help,
      tone: row.index_exists ? "current" : "missing",
      rebuild: () => vectorRebuild.mutate(row.backbone_id),
      pending: vectorRebuild.isPending,
      error: vectorRebuild.error,
      confirm: {
        title: `Rebuild the ${row.backbone_id} index?`,
        body: "Drops and recreates the search index. On a large library this takes a while, and similar-song search is slower until it finishes.",
      },
    });
  }
  if (search.data?.installed) {
    const s = search.data;
    const state = textSearchState(s);
    const total = s.with_vector + s.missing;
    rows.push({
      id: "textSearch",
      title: text("textSearch").title,
      detail: text("textSearch").help,
      tone:
        state === "gave-up" || (Boolean(s.build.error) && state === "waiting-retry")
          ? "error"
          : state === "running" || state === "waiting-for-analysis"
            ? "building"
            : s.ready && s.missing === 0
              ? "current"
              : "missing",
      progress: s.build.running
        ? { done: s.build.done, total: s.build.total }
        : s.missing > 0
          ? { done: s.with_vector, total }
          : undefined,
      // Vectors are only ever made, never remade: "Make missing" is the honest word for the one button.
      label: "Make missing",
      rebuild: () => searchWork.build.mutate(),
      pending: searchWork.build.isPending,
      error: searchWork.build.error,
    });
  }

  return {
    rows,
    stats: vectors.data ?? [],
    promote: vectorPromote,
    map,
    mapBuild,
    loading: map.isPending || moodMix.isPending || sound.isPending || compare.isPending || moods.isPending,
  };
}
