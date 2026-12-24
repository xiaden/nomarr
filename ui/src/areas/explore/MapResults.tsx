import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import {
  AREA_NONE,
  MAP_AREA_HELP,
  MAP_LINE_HELP,
  MAP_LOOK_HELP,
  areaTaken,
  lineTrip,
  mapListCap,
} from "@/copy/explore";
import { matchNote } from "@/copy/playlists";
import { formatCount } from "@/lib/format";
import { PLAYLIST_FILE_MAX } from "@/lib/downloadPlaylist";
import { songLabel, useSimilar } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Select } from "@/ui/Field";
import { DownloadPlaylist } from "@/ui/DownloadPlaylist";
import { PlayButton } from "@/ui/PlayButton";
import { type ListSong, SongList } from "@/ui/SongList";
import { Status } from "@/ui/Status";

import type { MapLine } from "./MapCanvas";
import { type MapSong, StaleMapError, fetchMapSongs } from "./mapData";
import { type Box, pickAlongLine, pointsInBox, spreadPick } from "./mapPick";
import { PointGrid } from "./libraryMap";
import { useMemo, useState } from "react";

/** How many songs a list from the map can take: a playlist file holds at most this many. */
export const LIST_SIZES = [25, 50, 100, PLAYLIST_FILE_MAX] as const;
const SIZE_DEFAULT = 25;

/** What the mode wants from the person, before they have drawn anything. */
export function MapHelp({ mode, pending }: { mode: "look" | "area" | "line"; pending?: boolean }) {
  const title = { look: "Pick a song", area: "Playlist from an area", line: "Playlist along a line" }[mode];
  return (
    <>
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mt-1 text-muted">
        {pending
          ? "The start is set. Now tap where it should end."
          : { look: MAP_LOOK_HELP, area: MAP_AREA_HELP, line: MAP_LINE_HELP }[mode]}
      </p>
    </>
  );
}

function SizePicker({
  value,
  onChange,
  available,
}: {
  value: number;
  onChange: (n: number) => void;
  available: number;
}) {
  return (
    <label className="mt-3 flex items-center gap-2 text-sm text-muted">
      Songs in the playlist
      <Select className="w-24" value={value} onChange={(event) => onChange(Number(event.target.value))}>
        {LIST_SIZES.filter((size) => size <= Math.max(SIZE_DEFAULT, available) || size === value).map((size) => (
          <option key={size} value={size}>
            {size}
          </option>
        ))}
      </Select>
    </label>
  );
}

/** The songs at the picked points, named by the server in as many requests as it takes; the order is the picks' order. */
function usePickedSongs(token: string, picked: readonly number[], backbone: string | undefined, onStale: () => void) {
  return useQuery({
    queryKey: ["library-map", "picked", token, backbone, picked.join(",")],
    enabled: picked.length > 0,
    retry: false,
    queryFn: async () => {
      try {
        const byIndex = await fetchMapSongs(token, picked, backbone);
        return picked.flatMap((index) => {
          const song = byIndex.get(index);
          return song ? [song] : [];
        });
      } catch (error) {
        if (error instanceof StaleMapError) onStale();
        throw error;
      }
    },
  });
}

const asListSong = (song: MapSong): ListSong => ({ fileId: song.file_id, title: song.title, artist: song.artist });

/** The songs inside a dragged box: how many it holds, a spread of them, and the download. */
export function AreaResult({
  area,
  x,
  y,
  token,
  backbone,
  family,
  onStale,
}: {
  area: Box;
  x: Float32Array;
  y: Float32Array;
  token: string;
  backbone: string | undefined;
  /** The genre family most of the box's songs belong to, when the colours are loaded. */
  family: string | undefined;
  onStale: () => void;
}) {
  const [size, setSize] = useState<number>(SIZE_DEFAULT);
  const inside = useMemo(() => pointsInBox(x, y, area), [x, y, area]);
  const picked = useMemo(() => spreadPick(inside, size), [inside, size]);
  const songs = usePickedSongs(token, picked, backbone, onStale);
  if (inside.length === 0) return <AreaNone />;
  return (
    <>
      <h2 className="text-lg font-semibold">{formatCount(inside.length)} songs here</h2>
      <p className="mt-1 text-muted">
        {areaTaken(inside.length, picked.length, family)}
        {inside.length > PLAYLIST_FILE_MAX && size === PLAYLIST_FILE_MAX ? ` ${mapListCap(PLAYLIST_FILE_MAX)}` : ""}
      </p>
      <SizePicker value={size} onChange={setSize} available={inside.length} />
      {songs.isLoading && (
        <Status kind="loading" className="mt-3">
          Naming the songs…
        </Status>
      )}
      {songs.isError && !(songs.error instanceof StaleMapError) && (
        <Status kind="error" className="mt-3">
          {songs.error.message}
        </Status>
      )}
      {songs.data && (
        <div className="mt-3">
          <SongList songs={songs.data.map(asListSong)} label="Songs in the area" />
          <DownloadPlaylist
            fileIds={songs.data.map((song) => song.file_id)}
            defaultName={family ? `Map area, ${family}` : "Map area"}
          />
        </div>
      )}
    </>
  );
}

function AreaNone() {
  return (
    <>
      <h2 className="text-lg font-semibold">No songs there</h2>
      <p className="mt-1 text-muted">{AREA_NONE}</p>
    </>
  );
}

/** The songs along a drawn line, in order from its start to its end, and the download. */
export function LineResult({
  line,
  grid,
  x,
  y,
  token,
  backbone,
  onStale,
}: {
  line: Required<MapLine>;
  grid: PointGrid;
  x: Float32Array;
  y: Float32Array;
  token: string;
  backbone: string | undefined;
  onStale: () => void;
}) {
  const [size, setSize] = useState<number>(SIZE_DEFAULT);
  const picked = useMemo(
    () => pickAlongLine(grid, x, y, line.from, line.to, size),
    [grid, x, y, line.from, line.to, size],
  );
  const songs = usePickedSongs(token, picked, backbone, onStale);
  const first = songs.data?.[0];
  const last = songs.data?.at(-1);
  return (
    <>
      <h2 className="text-lg font-semibold">{`A ${picked.length}-song trip`}</h2>
      {first && last && <p className="mt-1 text-muted">{lineTrip(first.title, last.title)}</p>}
      <SizePicker value={size} onChange={setSize} available={Math.max(x.length, size)} />
      {songs.isLoading && (
        <Status kind="loading" className="mt-3">
          Naming the songs…
        </Status>
      )}
      {songs.isError && !(songs.error instanceof StaleMapError) && (
        <Status kind="error" className="mt-3">
          {songs.error.message}
        </Status>
      )}
      {songs.data && (
        <div className="mt-3">
          <SongList songs={songs.data.map(asListSong)} label="Songs along the line" />
          <DownloadPlaylist fileIds={songs.data.map((song) => song.file_id)} defaultName="Map trip" />
        </div>
      )}
    </>
  );
}

/** The song under a picked point: play it, make a mix like it, open it, and the songs that sound closest. */
export function PickedResult({
  song,
  backbone,
  family,
  onOpen,
}: {
  song: MapSong;
  backbone: string | undefined;
  family: string | undefined;
  onOpen: () => void;
}) {
  const similar = useSimilar(song.file_id, backbone, 7);
  return (
    <>
      <div className="flex items-start gap-2">
        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-lg font-semibold">{song.title}</h2>
          <p className="truncate text-muted">{[song.artist, song.album].filter(Boolean).join(" · ")}</p>
          {family && <p className="mt-1 text-sm text-muted">{family}</p>}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <Link
          to={`/playlists?start=song&song=${encodeURIComponent(song.file_id)}&auto=1`}
          className="inline-flex h-10 items-center justify-center rounded-lg bg-accent px-4 text-sm font-medium text-accent-ink transition-colors hover:bg-accent-hover"
        >
          Make a mix like this
        </Link>
        <Button onClick={onOpen}>Open song</Button>
      </div>
      <h3 className="mt-4 text-sm font-medium">Sounds closest</h3>
      {similar.isLoading && (
        <Status kind="loading" className="mt-2">
          Finding songs that sound like this…
        </Status>
      )}
      {similar.isError && (
        <Status kind="error" className="mt-2">
          {similar.error.message}
        </Status>
      )}
      {similar.data && (
        <div className="mt-2">
          <SongList
            songs={similar.data.map(({ song: other, score }) => ({
              fileId: other.file_id,
              title: songLabel(other),
              artist: other.artist,
              note: matchNote(score),
            }))}
            label="Songs that sound closest"
            numbered={false}
          />
          <DownloadPlaylist
            fileIds={similar.data.map(({ song: other }) => other.file_id)}
            defaultName={`Like ${song.title}`}
          />
        </div>
      )}
    </>
  );
}
