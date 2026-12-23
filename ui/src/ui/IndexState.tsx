import { RefreshCw } from "lucide-react";

import { formatCount } from "@/lib/format";

import { Button } from "./Button";
import { ProgressBar } from "./Progress";
import { Status } from "./Status";

/** What the backend says about a search index (mood mix, sound neighbours). */
export interface IndexStatus {
  ready?: boolean;
  building?: boolean;
  stale?: boolean;
  error?: string | null;
  gave_up?: boolean;
  done?: number | null;
  total?: number | null;
  songs?: number | null;
}

/**
 * The one index-state widget: not built, building (an indeterminate bar when
 * the total is unknown), failed, ready. Progress is announced politely.
 * Pass `onBuild` to offer build / rebuild; phase-2 areas put it behind Advanced.
 */
export function IndexState({
  name,
  status,
  onBuild,
  pending,
  updatingText,
  buildingText,
  notBuiltText,
  staleText,
  buildLabel,
  plural = false,
}: {
  /** e.g. "mood mix index". */
  name: string;
  status: IndexStatus | undefined;
  onBuild?: () => void;
  pending?: boolean;
  updatingText?: string;
  buildingText?: string;
  notBuiltText?: string;
  /** Replaces the "it updates by itself" line when it will not (for example after Stop). */
  staleText?: string;
  /** The name is a plural ("song vectors"), so the default sentences say "were" and "them". */
  plural?: boolean;
  /** The button's label when the index is not built or is ready; defaults to "Build it now" and "Rebuild". */
  buildLabel?: string;
}) {
  if (!status) return null;
  const button = (label: string) =>
    onBuild && (
      <Button size="sm" onClick={onBuild} disabled={pending}>
        <RefreshCw className="size-4" /> {label}
      </Button>
    );
  if (status.building) {
    return (
      <div className="flex flex-col gap-2 text-sm text-muted" role="status" aria-live="polite">
        {status.ready
          ? (updatingText ?? `Updating the ${name} for new or re-analysed songs…`)
          : (buildingText ?? `Building the ${name}…`)}
        <ProgressBar done={status.done ?? 0} total={status.total ?? 0} label={`Building the ${name}`} />
      </div>
    );
  }
  if (status.error) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <Status kind="error" next={status.gave_up ? "Nomarr gave up retrying." : "Nomarr tries again on its own."}>
          Building the {name} failed: {status.error}
        </Status>
        {status.gave_up && button("Try again")}
      </div>
    );
  }
  if (!status.ready) {
    return (
      <div className="flex flex-wrap items-center gap-3 text-sm text-muted">
        {notBuiltText ??
          (plural
            ? `The ${name} aren't built yet. Nomarr builds them once songs are analysed.`
            : `The ${name} isn't built yet. Nomarr builds it once songs are analysed.`)}
        {button(buildLabel ?? "Build it now")}
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm text-muted">
      {status.stale
        ? (staleText ??
          `Some songs changed since the ${name} ${plural ? "were" : "was"} built; ${plural ? "they update" : "it updates"} by itself.`)
        : `Index ready · ${formatCount(status.songs)} songs`}
      {button(buildLabel ?? "Rebuild")}
    </div>
  );
}
