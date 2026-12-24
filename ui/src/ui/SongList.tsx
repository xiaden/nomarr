import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { PlayButton } from "@/ui/PlayButton";

/** A song in a list: what to show, and a play button when it can be played. */
export interface ListSong {
  fileId?: string | null;
  title: string;
  artist?: string | null;
  /** A short note at the end of the row, such as how close it sounds. */
  note?: ReactNode;
}

/**
 * The one list of songs: every made mix, map area, map line and similar-songs list shows its songs this way. It
 * scrolls inside its own box, so a long list never pushes the rest of the page away, and the box takes the keyboard.
 */
export function SongList({
  songs,
  label = "Songs in the list",
  numbered = true,
  className,
}: {
  songs: readonly ListSong[];
  label?: string;
  numbered?: boolean;
  className?: string;
}) {
  return (
    <ol
      tabIndex={0}
      aria-label={label}
      className={cn("max-h-[26rem] divide-y divide-line overflow-y-auto rounded-lg text-sm", className)}
    >
      {songs.map((song, index) => (
        <li key={`${song.fileId ?? song.title}-${index}`} className="flex items-center gap-1 py-1">
          {numbered && <span className="w-7 shrink-0 text-right text-muted tabular-nums">{index + 1}</span>}
          {song.fileId ? (
            <PlayButton song={{ fileId: song.fileId, title: song.title, artist: song.artist }} />
          ) : (
            <span className="size-8 shrink-0" />
          )}
          <span className="min-w-0 flex-1">
            <span className="block truncate">{song.title}</span>
            {song.artist && <span className="block truncate text-muted">{song.artist}</span>}
          </span>
          {song.note && <span className="shrink-0 pl-2 text-xs tabular-nums text-muted">{song.note}</span>}
        </li>
      ))}
    </ol>
  );
}
