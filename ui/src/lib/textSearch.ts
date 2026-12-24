import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";

export type TextSearchStatus = components["schemas"]["TextSearchStatus"];

/** What the one status sentence of text search is about; one kind per true state. */
export type TextSearchState =
  | "running"
  | "waiting-for-analysis"
  | "stopped"
  | "gave-up"
  | "waiting-retry"
  | "none-analysed"
  | "about-to-start"
  | "updating-by-itself"
  | "only-unreadable"
  | "ready";

export const TEXT_SEARCH_STATUS_KEY = ["text-search", "status"] as const;

/** How often the status is read while a run works, and while text search cannot answer yet. */
const POLL_RUNNING_MS = 2000;
const POLL_IDLE_MS = 10_000;

/**
 * The state of the song vectors, in the order the sentences are true: a run in progress (working, or waiting for
 * the analysis of songs to finish; it stays a run, so Stop is offered), a person's Stop, a failure (given up or
 * waiting for its retry), then what is left to make. Nomarr starts the work by itself, so "about-to-start" and
 * "updating-by-itself" need no press of a button.
 */
export function textSearchState(status: TextSearchStatus): TextSearchState {
  const { build } = status;
  if (build.running) return build.waiting_for_analysis ? "waiting-for-analysis" : "running";
  // A Stop with nothing left to make has nothing to continue; the state is then what remains.
  if (build.mode === "stopped" && status.missing > 0) return "stopped";
  // Giving up concerns songs still to make; with none missing an old failure says nothing.
  if (build.gave_up && status.missing > 0) return "gave-up";
  if (build.waiting_retry) return "waiting-retry";
  if (status.missing > 0) return status.ready ? "updating-by-itself" : "about-to-start";
  if (status.unreadable > 0) return "only-unreadable";
  return status.ready ? "ready" : "none-analysed";
}

/** Whether a status poll can still learn something new: a run, a retry, or songs still to make or retry. */
function pollsSlowly(data: TextSearchStatus | undefined): boolean {
  if (!data?.installed) return false;
  // A person's Stop is final until they continue it, and Continue refreshes the status itself.
  if (data.build.mode === "stopped" && data.missing > 0 && !data.build.running) return false;
  return !data.ready || data.build.waiting_retry || data.missing > 0 || data.unreadable > 0;
}

/**
 * The text search status, kept fresh: quickly while a run works, slowly while text search cannot answer yet.
 * Home, Settings and Explore read it through this one hook, so they share one request.
 */
export function useTextSearchStatus() {
  return useQuery({
    queryKey: TEXT_SEARCH_STATUS_KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/text-search/status")),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data?.build.running) return POLL_RUNNING_MS;
      return pollsSlowly(data) ? POLL_IDLE_MS : false;
    },
  });
}

/** Start (or continue) and stop the making of song vectors. */
export function useTextSearchWork() {
  const queryClient = useQueryClient();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: TEXT_SEARCH_STATUS_KEY });
  const build = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/text-search/backfill")),
    onSuccess: refresh,
  });
  const stop = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/text-search/backfill/stop")),
    onSuccess: refresh,
  });
  return { build, stop };
}
