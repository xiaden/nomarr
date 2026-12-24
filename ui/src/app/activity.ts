import type { Library } from "@/lib/libraries";
import { formatCount } from "@/lib/format";
import { describeLibrary } from "@/lib/stage";
import type { StatusSnapshot } from "@/lib/status";

/** What Nomarr is doing right now, in a few words ("Writing tags · 31,204 / 46,464"), or null when idle. */
export function describeActivity(libraries: readonly Library[] | undefined, snapshot: StatusSnapshot | undefined) {
  if (!libraries || !snapshot) return null;
  for (const library of libraries) {
    const status = snapshot.libraries.find((s) => s.library_uuid === library.library_uuid);
    const view = describeLibrary(library, status, snapshot);
    if (!view.busy) continue;
    const label =
      view.steps.scan === "active"
        ? "Reading files"
        : view.steps.analyse === "active"
          ? "Analysing"
          : view.steps.calibrate === "active"
            ? "Calibrating"
            : "Writing tags";
    const p = view.progress;
    return p && !p.unknown && p.total ? `${label} · ${formatCount(p.done)} / ${formatCount(p.total)}` : label;
  }
  return null;
}

/** The activity line when the pipeline is idle but something needs the person. */
export const needsText = (count: number): string => (count === 1 ? "1 thing needs you" : `${count} things need you`);
