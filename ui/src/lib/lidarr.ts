import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";

/** Whether the optional Lidarr connection is on and complete. Everything Lidarr in the UI keys off this. */
export function useLidarrStatus() {
  return useQuery({
    queryKey: ["lidarr", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/lidarr/status")),
  });
}

/** True only when Lidarr is on and complete; false while loading, so nothing about Lidarr flashes up. */
export function useLidarrReady(): boolean {
  const status = useLidarrStatus();
  return status.data?.enabled === true && status.data.configured === true;
}

export type LidarrLine = components["schemas"]["LidarrLineResponse"];

/** Songs are waiting or being worked on. */
export function lineIsBusy(line: LidarrLine | undefined): boolean {
  return line !== undefined && (line.waiting_songs > 0 || line.current !== null);
}

/** The songs sent to Lidarr: how many wait, what is being worked on, and the latest outcomes. Polls while any wait. */
export function useLidarrLine(enabled: boolean) {
  return useQuery({
    queryKey: ["lidarr", "line"],
    enabled,
    queryFn: async () => unwrap(await api.GET("/api/web/lidarr/line")),
    refetchInterval: (query) => {
      if (lineIsBusy(query.state.data)) return 3000;
      const counts = query.state.data?.counts;
      return counts?.artist_added || counts?.matched ? 60_000 : false; // waiting for Lidarr's own work can take hours
    },
  });
}

/** Refreshes the line and the re-acquire list, whose rows carry each song's own outcome. */
function useLineChanged() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["lidarr", "line"] });
    void queryClient.invalidateQueries({ queryKey: ["formats", "reacquire"] });
  };
}

/** Sends one song, before everything else in line. */
export function useSendToLidarr() {
  const onSuccess = useLineChanged();
  return useMutation({
    mutationFn: async (songId: string) =>
      unwrap(await api.POST("/api/web/lidarr/reacquire", { body: { song_ids: [songId] } })),
    onSuccess,
  });
}

/** Puts a whole re-acquire group in line, or its songs matching the search. */
export function useSendAllToLidarr() {
  const onSuccess = useLineChanged();
  return useMutation({
    mutationFn: async (group: { reason: string; search: string }) =>
      unwrap(await api.POST("/api/web/lidarr/reacquire/all", { body: group })),
    onSuccess,
  });
}

export function useStopLidarrLine() {
  const onSuccess = useLineChanged();
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/lidarr/line/stop")),
    onSuccess,
  });
}

export function useTestLidarr() {
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/lidarr/test")),
  });
}

export function useFlushLidarr() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/lidarr/flush")),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["lidarr", "status"] }),
  });
}
