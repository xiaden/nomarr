import { Download } from "lucide-react";
import { useState } from "react";

import { SONG_MIX_SAVE } from "@/copy/playlists";
import { leftOutNote, type SongMixSong, songCountLabel, useDownloadM3u } from "@/lib/songMix";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";

/**
 * A made path or mix: the songs in order with a play button each, and a way to save it. The name starts from
 * defaultName and is the person's after that; give each new result its own `key` so a second result starts afresh.
 */
export function SongMixList({
  title,
  songs,
  scoreLabel,
  defaultName,
  requested,
}: {
  title: string;
  songs: SongMixSong[];
  scoreLabel: string;
  defaultName: string;
  /** How many songs were asked for; when fewer came back the count says so. */
  requested?: number;
}) {
  const [name, setName] = useState(defaultName);
  const save = useDownloadM3u();
  return (
    <Card>
      <CardTitle aside={<span className="text-sm text-muted">{songCountLabel(songs.length, requested)}</span>}>
        {title}
      </CardTitle>
      {songs.length === 0 ? (
        <Status kind="empty">No songs came back.</Status>
      ) : (
        <>
          <table className="w-full text-sm">
            <thead className="sr-only">
              <tr>
                <th>Position</th>
                <th>Title</th>
                <th>Artist</th>
                <th>{scoreLabel}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {songs.map((song, index) => (
                <tr key={`${song.file_id ?? song.title}-${index}`}>
                  <td className="w-8 py-1.5 text-muted">{index + 1}</td>
                  <td className="py-1.5">
                    <span className="flex items-center gap-1">
                      {song.file_id && (
                        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
                      )}
                      {song.title}
                    </span>
                  </td>
                  <td className="py-1.5 text-muted">{song.artist}</td>
                  <td className="py-1.5 text-right tabular-nums text-muted" title={scoreLabel}>
                    {song.score.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <Input
              className="w-56"
              aria-label="Playlist name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Button
              tone="action"
              disabled={save.isPending || !name.trim()}
              onClick={() => save.mutate({ name, songs })}
            >
              <Download className="size-4" />
              Download playlist
            </Button>
          </div>
          <p className="mt-2 text-sm text-muted">{SONG_MIX_SAVE}</p>
          {save.isSuccess && save.variables && leftOutNote(save.data, save.variables.songs.length) && (
            <Status kind="empty" className="mt-2">
              {leftOutNote(save.data, save.variables.songs.length)}
            </Status>
          )}
          {save.isError && (
            <Status kind="error" className="mt-2">
              {save.error.message}
            </Status>
          )}
        </>
      )}
    </Card>
  );
}
