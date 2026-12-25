import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";

import { leave } from "./api";
import { getSessionToken } from "./session";

/** Mirrors LibraryPipelineService.snapshot() (streamed, so not in the OpenAPI schema). */
export interface StatusSnapshot {
  libraries: LibraryStatus[];
  calibration: {
    error: string | null;
    applying: boolean;
    apply_progress: { done: number; total: number };
  };
}

export interface LibraryStatus {
  library_uuid: string;
  name: string;
  pipeline: {
    scan_state: string;
    ml_state: string;
    tag_write_state: string;
    untagged_count: number | null;
    pending_write_count: number | null;
    write_outcome: string | null;
    library_auto_write: boolean;
    file_write_mode: string;
  } | null;
  scan: { status: string; files_found: number; files_processed: number; error: string | null } | null;
}

const STATUS_KEY = ["status"] as const;

/** Is the live event stream connected? "connecting" until the first answer. */
export type Connection = "connecting" | "live" | "reconnecting";

let connection: Connection = "connecting";
const listeners = new Set<() => void>();

function setConnection(next: Connection): void {
  if (connection === next) return;
  connection = next;
  listeners.forEach((listener) => listener());
}

/** Whether the status shown is live, or stale because the stream dropped. */
export function useConnection(): Connection {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => connection,
  );
}

/** Parse server-sent events out of a text stream, calling onEvent for each complete event. */
export function parseEvents(buffer: string, onEvent: (event: string, data: string) => void): string {
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let event = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (data.length) onEvent(event, data.join("\n"));
  }
  return rest;
}

/**
 * Keep the shared status snapshot live from /api/web/events.
 * Mount once (in the app shell); read it anywhere with useStatus().
 */
export function useStatusStream(): void {
  const queryClient = useQueryClient();
  useEffect(() => {
    const controller = new AbortController();
    let retry = 1000;

    async function connect(): Promise<void> {
      while (!controller.signal.aborted) {
        try {
          const response = await fetch("/api/web/events", {
            headers: { Authorization: `Bearer ${getSessionToken() ?? ""}` },
            signal: controller.signal,
          });
          if (response.status === 401) {
            leave();
            return;
          }
          if (!response.ok || !response.body) throw new Error(`events ${response.status}`);
          retry = 1000;
          setConnection("live");
          const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
          let buffer = "";
          for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer = parseEvents(buffer + value, (event, data) => {
              if (event === "status") {
                queryClient.setQueryData(STATUS_KEY, JSON.parse(data) as StatusSnapshot);
                // Status changed, so counts on the library records may have too.
                void queryClient.invalidateQueries({ queryKey: ["libraries"] });
              }
            });
          }
        } catch {
          if (controller.signal.aborted) return;
        }
        setConnection("reconnecting");
        await new Promise((resolve) => setTimeout(resolve, retry));
        retry = Math.min(retry * 2, 15000);
      }
    }

    void connect();
    return () => {
      controller.abort();
      setConnection("connecting");
    };
  }, [queryClient]);
}

/** The latest status snapshot (undefined until the first event arrives). */
export function useStatus(): StatusSnapshot | undefined {
  return useQuery<StatusSnapshot>({ queryKey: STATUS_KEY, queryFn: () => new Promise(() => {}), staleTime: Infinity })
    .data;
}
