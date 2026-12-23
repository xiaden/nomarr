import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";

/** Web-editable configuration (secrets come back null). */
export function useConfig() {
  return useQuery({
    queryKey: ["config"],
    queryFn: async () => unwrap(await api.GET("/api/web/config")) as Record<string, unknown>,
  });
}

export function useSetConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ key, value }: { key: string; value: string }) =>
      unwrap(await api.POST("/api/web/config", { body: { key, value } })),
    onSuccess: (_data, { key }) => {
      // The Lidarr card and Curate read the connection's status from the server, which reads these settings.
      if (key.startsWith("lidarr_")) void queryClient.invalidateQueries({ queryKey: ["lidarr"] });
      return queryClient.invalidateQueries({ queryKey: ["config"] });
    },
  });
}
