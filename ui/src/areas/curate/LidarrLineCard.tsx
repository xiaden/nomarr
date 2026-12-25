import { Square } from "lucide-react";

import { LINE_TITLE, OUTCOME_COUNTS } from "@/copy/lidarr";
import { formatCount, plural } from "@/lib/format";
import { lineIsBusy, useStopLidarrLine, type LidarrLine } from "@/lib/lidarr";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Status } from "@/ui/Status";

/** What was sent to Lidarr as a whole: how many songs wait, what is being worked on, and what came of the rest. */
export function LidarrLineCard({ line }: { line: LidarrLine }) {
  const stop = useStopLidarrLine();
  const counted = OUTCOME_COUNTS.filter(([outcome]) => line.counts[outcome]);
  if (!lineIsBusy(line) && counted.length === 0) return null;
  const canStop = line.waiting_songs > 0 || Boolean(line.counts.artist_added || line.counts.matched);
  return (
    <Card>
      <CardTitle
        aside={
          canStop && (
            <Button size="sm" tone="ghost" disabled={stop.isPending} onClick={() => stop.mutate()}>
              <Square className="size-4" /> Stop
            </Button>
          )
        }
      >
        {LINE_TITLE}
      </CardTitle>
      <div className="space-y-1 text-sm" role="status" aria-live="polite">
        {line.waiting_songs > 0 && (
          <p>
            {plural(line.waiting_songs, "song")} in {plural(line.waiting_albums, "album")} still waiting.
          </p>
        )}
        {line.held && line.waiting_songs > 0 ? (
          <p>On hold: {line.held}. Nomarr tries again every minute.</p>
        ) : (
          line.current && <p className="truncate">Working on {line.current}</p>
        )}
      </div>
      {counted.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {counted.map(([outcome, label]) => (
            <li key={outcome}>
              <span className="tabular-nums">{formatCount(line.counts[outcome])}</span> {label}
            </li>
          ))}
        </ul>
      )}
      {stop.isError && <Status kind="error">{stop.error.message}</Status>}
    </Card>
  );
}
