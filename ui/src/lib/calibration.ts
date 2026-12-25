import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";

/**
 * The calibration Nomarr ships (what Research draws), whether a mood update is running, and the button that starts
 * one. Home and Settings use this one hook, and Research reads the same queries for its charts.
 */
export function useCalibration() {
  const queryClient = useQueryClient();
  const shipped = useQuery({
    queryKey: ["research", "calibration"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration")),
    staleTime: Infinity,
  });
  const apply = useQuery({
    queryKey: ["research", "apply"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/apply/status")),
    refetchInterval: (query) => (query.state.data?.is_running ? 1500 : false),
  });
  const applyNow = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/calibration/apply/start")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research"] }),
  });
  return { shipped, apply, applyNow };
}
