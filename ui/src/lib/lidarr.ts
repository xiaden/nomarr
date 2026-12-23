import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";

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

/** What became of each song sent to Lidarr; polls while any is still being searched. */
export function useLidarrRequests(enabled: boolean) {
  return useQuery({
    queryKey: ["lidarr", "requests"],
    enabled,
    queryFn: async () => unwrap(await api.GET("/api/web/lidarr/requests")),
    refetchInterval: (query) =>
      query.state.data?.requests.some((request) => request.outcome === "searching") ? 3000 : false,
  });
}

/** Most songs one re-acquire request may name (the server's LIDARR_REACQUIRE_MAX_SONGS). */
const REACQUIRE_MAX_SONGS = 500;

export function useSendToLidarr() {
  const queryClient = useQueryClient();
  return useMutation({
    // The server takes at most REACQUIRE_MAX_SONGS per request, so a long list goes in parts.
    mutationFn: async ({ songIds, force }: { songIds: string[]; force?: boolean }) => {
      let accepted = 0;
      for (let start = 0; start < songIds.length; start += REACQUIRE_MAX_SONGS) {
        const part = songIds.slice(start, start + REACQUIRE_MAX_SONGS);
        const answer = unwrap(
          await api.POST("/api/web/lidarr/reacquire", { body: { song_ids: part, force: force ?? false } }),
        );
        accepted += answer.accepted;
      }
      return { accepted };
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["lidarr", "requests"] }),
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
