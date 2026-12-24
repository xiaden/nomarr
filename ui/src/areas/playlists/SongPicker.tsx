import { useDeferredValue, useState, type ReactNode } from "react";

import type { PickedSong } from "@/lib/songMix";
import { songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { PlayButton } from "@/ui/PlayButton";
import { SearchField } from "@/ui/SearchField";
import { Status } from "@/ui/Status";

/** Search the library and pick one song; the same search the mood mix seed uses. */
export function SongPicker({
  label,
  picked,
  onPick,
  markFor,
  blocked,
  none = "Nothing picked yet.",
  pickedPrefix = "",
  closeOnPick = false,
  listClassName = "max-h-56",
}: {
  label: string;
  picked?: PickedSong;
  onPick: (song: PickedSong) => void;
  /** A short note for a song that cannot be picked now (already added, on the other side); it is shown and the song is not clickable. */
  markFor?: (fileId: string) => string | undefined;
  /** A reason nothing more can be picked; shown under the list, and no song is clickable. */
  blocked?: string;
  /** What shows while nothing is picked. */
  none?: ReactNode;
  pickedPrefix?: string;
  /** For a picker that takes one song: the result list closes once it has it. */
  closeOnPick?: boolean;
  listClassName?: string;
}) {
  const [text, setText] = useState("");
  const deferred = useDeferredValue(text);
  const songs = useSongSearch(deferred, 0);
  const searching = Boolean(deferred) && (songs.isPending || songs.isPlaceholderData || deferred !== text);
  return (
    <div>
      <SearchField
        label={label}
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder={`${label}…`}
      />
      {blocked && (
        <Status kind="empty" className="mt-2">
          {blocked}
        </Status>
      )}
      {deferred && searching && (
        <Status kind="loading" className="mt-2">
          Searching…
        </Status>
      )}
      {deferred && !searching && songs.isError && (
        <Status kind="error" className="mt-2">
          {`Search failed: ${songs.error.message}`}
        </Status>
      )}
      {deferred && !searching && !songs.isError && songs.data?.files.length === 0 && (
        <Status kind="empty" className="mt-2">
          No songs match.
        </Status>
      )}
      {deferred && !searching && songs.data && songs.data.files.length > 0 && (
        <ul className={`mt-2 overflow-y-auto text-sm ${listClassName}`}>
          {songs.data.files.map((song) => {
            const mark = markFor?.(song.file_id);
            const disabled = Boolean(mark) || Boolean(blocked);
            return (
              <li key={song.file_id} className="flex items-center gap-1">
                <PlayButton song={toPlayable(song)} />
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => {
                    onPick({ fileId: song.file_id, title: songLabel(song), artist: song.artist ?? "" });
                    if (closeOnPick) setText("");
                  }}
                  className={`flex w-full min-w-0 items-center gap-2 rounded px-2 py-1 text-left hover:bg-raised disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:bg-transparent ${song.file_id === picked?.fileId ? "text-accent" : ""}`}
                >
                  <span className="min-w-0 flex-1 truncate">
                    {songLabel(song)} · {song.artist ?? ""}
                  </span>
                  {mark && <span className="shrink-0 text-muted">{mark}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {deferred && !searching && songs.data && songs.data.total > songs.data.files.length && (
        <p className="mt-1 text-sm text-muted">
          Showing the first {songs.data.files.length} matches; type more to narrow them.
        </p>
      )}
      <p className="mt-2 break-words text-sm">
        {picked ? (
          <>
            {pickedPrefix && <span className="text-muted">{pickedPrefix}</span>}
            {picked.title} · {picked.artist}
          </>
        ) : (
          <span className="text-muted">{none}</span>
        )}
      </p>
    </div>
  );
}
