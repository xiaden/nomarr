import { PenLine, RefreshCw } from "lucide-react";

import { type Library, useLibraryActions } from "@/lib/libraries";
import { describeLibrary } from "@/lib/stage";
import { useStatus } from "@/lib/status";
import { Button } from "@/ui/Button";
import { ProgressBar } from "@/ui/Progress";

/** One library's happy-path status: a sentence, a progress bar, and the obvious next action. */
export function LibraryNow({ library }: { library: Library }) {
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
      {status?.scan?.error && !view.busy && <p className="text-sm text-alert">Last scan: {status.scan.error}</p>}
      {error && <p className="text-sm text-alert">{error.message}</p>}
      {view.next && (
        <div>
          {view.next === "scan" ? (
            <Button tone="primary" size="sm" onClick={() => actions.scan.mutate({ library, full: true })}>
              <RefreshCw className="size-4" /> Scan now
            </Button>
          ) : (
            <Button tone="primary" size="sm" onClick={() => actions.writeTags.mutate({ library })}>
              <PenLine className="size-4" /> Write tags
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
