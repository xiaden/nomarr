import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";

/**
 * Calibration: when it last ran, whether a measurement or an apply is running, and the two buttons that start them.
 * Home and Settings use this one hook, and Research reads the same queries for its charts.
 */
export function useCalibration() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ["research", "calibration-status"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/status")),
  });
  const generation = useQuery({
    queryKey: ["research", "generation"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/histogram/status")),
    refetchInterval: (query) => (query.state.data?.is_running ? 1500 : false),
  });
  const apply = useQuery({
    queryKey: ["research", "apply"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/apply/status")),
    refetchInterval: (query) => (query.state.data?.is_running ? 1500 : false),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["research"] });
  const generate = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/calibration/histogram/start")),
    onSuccess: refresh,
  });
  const applyNow = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/calibration/apply/start")),
    onSuccess: refresh,
  });
  return { status, generation, apply, generate, applyNow };
}
