import { Download } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { downloadedPlaylist, downloadPlaylistCut, DOWNLOAD_PLAYLIST_NOTE } from "@/copy/playlists";
import { PLAYLIST_FILE_MAX, fileIdsForPlaylist, leftOutNote, useDownloadPlaylist } from "@/lib/downloadPlaylist";
import { Button } from "@/ui/Button";
import { Input, Label } from "@/ui/Field";
import { Status } from "@/ui/Status";

/**
 * The one way every list in Nomarr becomes a playlist file: a name and one button. The name follows `defaultName`
 * until the person types their own, so a list that is made again gets its new default name.
 */
export function DownloadPlaylist({ fileIds, defaultName }: { fileIds: readonly string[]; defaultName: string }) {
  const [typed, setTyped] = useState<string | null>(null);
  const name = typed ?? defaultName;
  const save = useDownloadPlaylist();
  const { cut } = fileIdsForPlaylist(fileIds);
  const note = save.isSuccess ? leftOutNote(save.data.trackCount, save.data.sent) : undefined;
  return (
    <div className="mt-4">
      <div className="flex flex-wrap items-end gap-2">
        <Label text="Playlist name" className="w-full sm:w-64">
          <Input value={name} onChange={(event) => setTyped(event.target.value)} />
        </Label>
        <Button
          tone="primary"
          disabled={save.isPending || !name.trim() || fileIds.length === 0}
          onClick={() => save.mutate({ name: name.trim(), fileIds })}
        >
          <Download className="size-4" />
          Download playlist
        </Button>
      </div>
      {save.isSuccess && (
        <Status kind="done" className="mt-2">
          {downloadedPlaylist(save.variables.name)}
        </Status>
      )}
      {cut > 0 && <p className="mt-2 text-sm text-muted">{downloadPlaylistCut(fileIds.length, PLAYLIST_FILE_MAX)}</p>}
      <p className="mt-2 text-sm text-muted">
        {DOWNLOAD_PLAYLIST_NOTE}{" "}
        <Link className="text-accent hover:underline" to="/settings?section=navidrome">
          Settings
        </Link>
        .
      </p>
      {save.isSuccess && save.data.savedPath && (
        <Status kind="done" className="mt-2">
          A copy was also saved to {save.data.savedPath}.
        </Status>
      )}
      {note && (
        <Status kind="empty" className="mt-2">
          {note}
        </Status>
      )}
      {save.isError && (
        <Status kind="error" className="mt-2">
          {save.error.message}
        </Status>
      )}
    </div>
  );
}
