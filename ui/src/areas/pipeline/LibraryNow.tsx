import { PenLine } from "lucide-react";

import { type Library, useLibraryActions } from "@/lib/libraries";
import { describeLibrary } from "@/lib/stage";
import { useStatus } from "@/lib/status";
import { Button } from "@/ui/Button";
import { ProgressBar } from "@/ui/Progress";
import { Status } from "@/ui/Status";

/**
 * One library's happy-path status: a sentence and a progress bar.
 * `withWrite` adds the "Write tags" button when tags are waiting (Pipeline). Home leaves it off:
 * its next-step line owns the action, so there is one button, not two.
 */
export function LibraryNow({ library, withWrite = false }: { library: Library; withWrite?: boolean }) {
  const snapshot = useStatus();
  const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
  const view = describeLibrary(library, status, snapshot);
  const actions = useLibraryActions();
  const error = actions.scan.error ?? actions.writeTags.error;

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-lg font-medium">{view.headline}</p>
        {view.detail && <p className="text-sm text-muted">{view.detail}</p>}
      </div>
      {view.progress && <ProgressBar {...view.progress} />}
      {status?.scan?.error && !view.busy && <Status kind="error">Last scan: {status.scan.error}</Status>}
      {error && <Status kind="error">{error.message}</Status>}
      {withWrite && view.next === "write" && (
        <div>
          <Button tone="action" size="sm" onClick={() => actions.writeTags.mutate({ library })}>
            <PenLine className="size-4" /> Write tags
          </Button>
        </div>
      )}
    </div>
  );
}
