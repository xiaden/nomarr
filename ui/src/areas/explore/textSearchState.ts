import type { components } from "@/lib/api-schema";

type Status = components["schemas"]["TextSearchStatus"];

/** What the one status sentence of text search is about; one kind per true state. */
export type TextSearchState =
  | "running"
  | "waiting-for-analysis"
  | "not-started"
  | "stopped"
  | "gave-up"
  | "waiting-retry"
  | "none-analysed"
  | "about-to-start"
  | "updating-by-itself"
  | "only-unreadable"
  | "ready";

/**
 * The state of the song vectors, in the order the sentences are true: a run in progress (working, or waiting for
 * the analysis of songs to finish; it stays a run, so Stop is offered), a person's Stop,
 * nothing started yet, a failure (given up or waiting for its retry), then what is left to make.
 * "about-to-start" and "updating-by-itself" need the mode "on": before a first Build nothing starts by itself.
 */
export function textSearchState(status: Status): TextSearchState {
  const { build } = status;
  if (build.running) return build.waiting_for_analysis ? "waiting-for-analysis" : "running";
  // A Stop with nothing left to make has nothing to continue; the state is then what remains.
  if (build.mode === "stopped" && status.missing > 0) return "stopped";
  // Before a first Build nothing starts by itself, whether or not some new songs are already searchable.
  if (build.mode === "not_started" && status.missing > 0) return "not-started";
  // Giving up concerns songs still to make; with none missing an old failure says nothing.
  if (build.gave_up && status.missing > 0) return "gave-up";
  if (build.waiting_retry) return "waiting-retry";
  if (status.missing > 0) return status.ready ? "updating-by-itself" : "about-to-start";
  if (status.unreadable > 0) return "only-unreadable";
  return status.ready ? "ready" : "none-analysed";
}
