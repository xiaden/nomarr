import type { Library } from "@/lib/libraries";
import { describeLibrary } from "@/lib/stage";
import type { StatusSnapshot } from "@/lib/status";

/** The one thing Home suggests next, derived from the same status the cards use. */
export type NextStep =
  | { kind: "connecting" }
  | { kind: "add" }
  | { kind: "working"; names: string[] }
  | { kind: "scan"; library: Library }
  | { kind: "write"; library: Library; files: number }
  | { kind: "stopped"; names: string[] }
  | { kind: "explore" };

/**
 * Which step comes next. Order matters, most urgent first:
 * no library -> add one; any step running -> wait; a library never scanned -> scan it;
 * analysed tags not yet in files -> write them; a library idle but not finished -> say so;
 * otherwise everything is done -> explore.
 */
export function nextStep(libraries: Library[] | undefined, snapshot: StatusSnapshot | undefined): NextStep {
  if (!libraries) return { kind: "connecting" };
  if (libraries.length === 0) return { kind: "add" };
  if (!snapshot) return { kind: "connecting" };
  const views = libraries.map((library) => {
    const status = snapshot.libraries.find((entry) => entry.library_uuid === library.library_uuid);
    return { library, status, view: describeLibrary(library, status, snapshot) };
  });
  if (views.some(({ status }) => !status?.pipeline)) return { kind: "connecting" };
  const busy = views.filter(({ view }) => view.busy);
  if (busy.length > 0) return { kind: "working", names: busy.map(({ library }) => library.name) };
  const scan = views.find(({ view }) => view.next === "scan");
  if (scan) return { kind: "scan", library: scan.library };
  const write = views.find(({ view }) => view.next === "write");
  if (write) return { kind: "write", library: write.library, files: write.status?.pipeline?.pending_write_count ?? 0 };
  const unfinished = views.filter(({ view }) => view.steps.analyse !== "done" || view.steps.calibrate !== "done");
  if (unfinished.length > 0) return { kind: "stopped", names: unfinished.map(({ library }) => library.name) };
  return { kind: "explore" };
}
