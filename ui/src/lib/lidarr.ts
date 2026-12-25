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
      // Lidarr's own work, downloads included, can take hours.
      return counts?.artist_added || counts?.matched || counts?.grabbed || counts?.queued ? 60_000 : false;
    },
  });
}

/** Refreshes the line and the re-acquire list, whose songs carry their own outcomes. */
function useLineChanged() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ["lidarr", "line"] });
    void queryClient.invalidateQueries({ queryKey: ["formats", "reacquire"] });
  };
}

/** Sends one album (named by the id the list gives it), before everything else in line. */
export function useSendToLidarr() {
  const onSuccess = useLineChanged();
  return useMutation({
    mutationFn: async (albumId: string) =>
      unwrap(await api.POST("/api/web/lidarr/reacquire", { body: { album_ids: [albumId] } })),
    onSuccess,
  });
}

/** Puts a whole re-acquire group in line, or its songs matching the search, with the rest of their albums. */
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
