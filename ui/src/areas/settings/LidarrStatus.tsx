import { LIDARR_HOW } from "@/copy/lidarr";
import { useFlushLidarr, useLidarrStatus, useTestLidarr } from "@/lib/lidarr";
import { Button } from "@/ui/Button";
import { Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

/** Under the Lidarr settings: what is saved, a connection test, and how many changed folders wait for Lidarr. */
export function LidarrStatus() {
  const status = useLidarrStatus();
  const test = useTestLidarr();
  const flush = useFlushLidarr();
  const state = status.data;
  const ready = state?.enabled === true && state.configured;

  return (
    <div className="mt-3 grid gap-2 border-t border-line pt-3">
      {state && !state.enabled && <p className="text-sm text-muted">Off.</p>}
      {state?.enabled && !state.configured && (
        <p className="text-sm text-muted">On, but the address or API key is missing. Save them to finish.</p>
      )}
      {ready && state.queued_folders > 0 && (
        <p className="text-sm text-muted">
          {state.queued_folders} changed folder{state.queued_folders === 1 ? "" : "s"} waiting to be reported to Lidarr.
          {state.last_error && ` Last problem: ${state.last_error}`}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={!ready || test.isPending} onClick={() => test.mutate()}>
          {test.isPending ? "Testing…" : "Test connection"}
        </Button>
        {ready && state.queued_folders > 0 && (
          <Button size="sm" tone="ghost" disabled={flush.isPending} onClick={() => flush.mutate()}>
            Report waiting folders now
          </Button>
        )}
        {test.data && <Status kind={test.data.ok ? "done" : "error"}>{test.data.message}</Status>}
        {test.isError && <Status kind="error">{test.error.message}</Status>}
        {flush.isError && <Status kind="error">{flush.error.message}</Status>}
        {flush.data && <Status kind="done">Reported {flush.data.reported}.</Status>}
      </div>
      <Explain id="settings.lidarr" title="How the Lidarr connection works">
        {LIDARR_HOW}
      </Explain>
    </div>
  );
}
