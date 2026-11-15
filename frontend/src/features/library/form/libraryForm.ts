/**
 * libraryForm.ts - Cohesive pure concern for the Library create/edit form.
 *
 * Holds the write-authority label/color maps, the watch-mode label/color maps,
 * and the shared write-mode type. Pure, dependency-free (imports nothing from
 * the product source other than API types) so it can be unit-tested in isolation.
 */

import type { RecoveryOutcome } from "../../../shared/api/processing";

export type FormFileWriteMode = "none" | "minimal" | "full";

export type FormWatchMode = "off" | "event" | "poll";
export type FormWatchColor = "default" | "success" | "warning";
export type FormWriteColor = "default" | "primary" | "secondary";

export type TagWriteOutcome = RecoveryOutcome;

export const getWatchModeLabel = (mode: string): string => {
  switch (mode) {
    case "event":
      return "Event";
    case "poll":
      return "Poll";
    default:
      return "Off";
  }
};

export const getWatchModeColor = (mode: string): "default" | "success" | "warning" => {
  switch (mode) {
    case "event":
      return "success";
    case "poll":
      return "warning";
    default:
      return "default";
  }
};

export const getWriteModeLabel = (mode: FormFileWriteMode): string => {
  switch (mode) {
    case "none":
      return "None";
    case "minimal":
      return "Minimal";
    case "full":
      return "Full";
  }
};

export const getWriteModeColor = (mode: FormFileWriteMode): "default" | "primary" | "secondary" => {
  switch (mode) {
    case "none":
      return "default";
    case "minimal":
      return "secondary";
    case "full":
      return "primary";
  }
};

export const getWriteOutcomeMessage = (
  outcome: TagWriteOutcome | undefined | null,
  requestedMode?: string | null | undefined
): string | null => {
  if (!outcome) return null;
  switch (outcome) {
    case "written":
      return "Database metadata was projected to files.";
    case "partial":
    case "not_written":
      return "Tag write remains pending; manual reconciliation is required.";
    case "indeterminate":
      return "No destructive recovery occurred because file evidence was indeterminate.";
    case "raced":
    case "failed":
      return "No destructive recovery occurred; the operation raced or failed and can be retried.";
    case "replacement":
      return "Replacement audio was detected; reimport and downstream ML processing are required.";
    case "deferred":
      return "Watcher work was deferred and will be retried later.";
    case "conflict":
      return "This library has a lifecycle conflict; retry after the active operation completes.";
    case "unavailable":
      return "The selected run result is unavailable; refresh status before retrying.";
    case "evicted":
      return "The selected run result was evicted; refresh status before retrying.";
    case "active":
      return `Tag write is active (${requestedMode !== undefined && requestedMode !== null ? requestedMode : "none"}).`;
    default:
      return null;
  }
};
