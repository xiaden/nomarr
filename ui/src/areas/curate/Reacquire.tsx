import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, Send } from "lucide-react";
import { useDeferredValue, useId, useState } from "react";
import { Link } from "react-router";

import { LEFT_OUT_POINTER, leftOutLine, REACQUIRE_INTRO } from "@/copy/curate";
import { OUTCOME_LABEL, SEND_ALL_BODY, SEND_ALL_LABEL, SEND_LABEL } from "@/copy/lidarr";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { formatCount, plural } from "@/lib/format";
import { lineIsBusy, useLidarrLine, useLidarrReady, useSendAllToLidarr, useSendToLidarr } from "@/lib/lidarr";
import { songLabel, toPlayable } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input } from "@/ui/Field";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";

import { LidarrLineCard } from "./LidarrLineCard";
import { albumCanBeSent, albumOutcome, type SongOutcome } from "./reacquireOutcome";

type Group = components["schemas"]["ReacquireResponse"]["groups"][number];
type Album = Group["albums"][number];
type Song = Album["songs"][number];
type LidarrRequest = components["schemas"]["LidarrRequestResponse"];

/** The reason of files without a byte: nothing to keep, so nothing to dismiss. */
const EMPTY_FILE_REASON = "empty file";

/** Albums listed per reason and page. */
const REACQUIRE_PAGE = 100;

/** How often the list itself is read again while albums are sent; the line's latest outcomes fill the time between. */
const LIST_REFRESH_MS = 60_000;

/** Present only while the Lidarr connection is on: what was sent, and how to send more. */
interface LidarrControls {
  latest: Map<string, LidarrRequest>;
  sending: boolean;
  onSend: (albumId: string) => void;
  onSendAll: (reason: string) => void;
}

/** Songs flagged during conversion as worth finding a better copy of, grouped by why and then by album. */
export function Reacquire() {
  const queryClient = useQueryClient();
  const [typed, setTyped] = useState("");
  const search = useDeferredValue(typed.trim());
  // The optional Lidarr connection: nothing below mentions Lidarr unless Settings has it on and complete.
  const lidarr = useLidarrReady();
  const line = useLidarrLine(lidarr);
  const refetchInterval = lidarr && lineIsBusy(line.data) ? LIST_REFRESH_MS : false;
  // The first page of every reason; each group pages through the rest of its albums on its own.
  const list = useQuery({
    queryKey: ["formats", "reacquire", "first", search],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/format-conversion/reacquire", {
          params: { query: { limit: REACQUIRE_PAGE, search } },
        }),
      ),
    placeholderData: keepPreviousData,
    refetchInterval,
  });
  const changed = () => {
    void queryClient.invalidateQueries({ queryKey: ["formats", "reacquire"] });
    void queryClient.invalidateQueries({ queryKey: ["curate", "pending"] });
  };
  const dismissSong = useMutation({
    mutationFn: async (songId: string) =>
      unwrap(await api.POST("/api/web/format-conversion/reacquire/dismiss", { body: { song_id: songId } })),
    onSuccess: changed,
  });
  const dismissAlbum = useMutation({
    mutationFn: async (albumId: string) =>
      unwrap(await api.POST("/api/web/format-conversion/reacquire/dismiss-album", { body: { album_id: albumId } })),
    onSuccess: changed,
  });
  const send = useSendToLidarr();
  const sendAll = useSendAllToLidarr();
  const latest = new Map((line.data?.recent ?? []).map((request) => [request.song_id, request]));
  const dismissError = dismissSong.error ?? dismissAlbum.error;

  return (
    <>
      <Card>
        <p className="text-sm text-muted">{REACQUIRE_INTRO}</p>
        <Input
          type="search"
          className="mt-3 max-w-md"
          maxLength={200}
          aria-label="Search the songs to re-acquire"
          placeholder="Search by song, artist, album or folder"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
        {list.data && list.data.left_out_songs > 0 && (
          <p className="mt-3 text-sm text-muted">
            {leftOutLine(list.data.left_out_songs)}{" "}
            <Link to="?tab=formats" className="underline">
              {LEFT_OUT_POINTER}
            </Link>
          </p>
        )}
      </Card>
      {list.isPending && (
        <Card>
          <Status kind="loading">Loading the flagged songs…</Status>
        </Card>
      )}
      {list.isError && (
        <Card>
          <Status kind="error">{list.error.message}</Status>
        </Card>
      )}
      {list.isSuccess && list.data.groups.length === 0 && (
        <Card>
          <Status kind="empty">{search ? `No flagged song matches "${search}".` : "Nothing flagged."}</Status>
        </Card>
      )}
      {dismissError && (
        <Card>
          <Status kind="error">{dismissError.message}</Status>
        </Card>
      )}
      {lidarr && (send.error ?? sendAll.error) && (
        <Card>
          <Status kind="error">{(send.error ?? sendAll.error)!.message}</Status>
        </Card>
      )}
      {lidarr && line.data && <LidarrLineCard line={line.data} />}
      {list.data?.groups.map((group) => (
        <ReacquireGroupCard
          key={`${group.reason} ${search}`}
          group={group}
          search={search}
          dismissing={dismissSong.isPending || dismissAlbum.isPending}
          onDismissSong={(songId) => dismissSong.mutate(songId)}
          onDismissAlbum={(albumId) => dismissAlbum.mutate(albumId)}
          refetchInterval={refetchInterval}
          lidarr={
            lidarr
              ? {
                  latest,
                  sending: send.isPending || sendAll.isPending,
                  onSend: (albumId) => send.mutate(albumId),
                  onSendAll: (reason) => sendAll.mutate({ reason, search }),
                }
              : undefined
          }
        />
      ))}
    </>
  );
}

/** What each song of an album came to: the line's latest outcome when it has one, else what the list read. */
function songOutcomes(album: Album, lidarr: LidarrControls | undefined): SongOutcome[] {
  return album.songs.map((song) => {
    const newest = lidarr?.latest.get(song.file_id);
    return { outcome: newest?.outcome ?? song.outcome, detail: newest ? newest.detail : song.detail };
  });
}

/** One reason's albums: the first page from the list, then "show more" pages by offset until all are shown. */
function ReacquireGroupCard({
  group,
  search,
  dismissing,
  onDismissSong,
  onDismissAlbum,
  refetchInterval,
  lidarr,
}: {
  group: Group;
  search: string;
  dismissing: boolean;
  onDismissSong: (songId: string) => void;
  onDismissAlbum: (albumId: string) => void;
  refetchInterval: number | false;
  lidarr?: LidarrControls;
}) {
  const [wantMore, setWantMore] = useState(false);
  const more = useInfiniteQuery({
    queryKey: ["formats", "reacquire", "more", group.reason, search],
    enabled: wantMore,
    refetchInterval,
    initialPageParam: REACQUIRE_PAGE,
    queryFn: async ({ pageParam }) => {
      const data = unwrap(
        await api.GET("/api/web/format-conversion/reacquire", {
          params: { query: { reason: group.reason, offset: pageParam, limit: REACQUIRE_PAGE, search } },
        }),
      );
      return data.groups[0]?.albums ?? [];
    },
    getNextPageParam: (last, pages) =>
      last.length < REACQUIRE_PAGE ? undefined : REACQUIRE_PAGE + pages.length * REACQUIRE_PAGE,
  });
  // A dismiss shifts every later album up one place while the pages refetch, so an album can briefly
  // sit in two pages; it is shown once, by the key the server grouped it by (its id changes with its first song).
  const seen = new Set<string>();
  const albums = [...group.albums, ...(wantMore ? (more.data?.pages.flat() ?? []) : [])].filter(
    (album) => !seen.has(album.folder_key) && seen.add(album.folder_key),
  );

  return (
    <Card className="p-0">
      <div className="border-b border-line px-4 py-3">
        <CardTitle
          aside={
            <span className="flex flex-wrap items-center justify-end gap-2 text-sm text-muted">
              {lidarr && group.sendable_albums > 0 && (
                <ConfirmButton
                  tone="quiet"
                  title={`Send ${plural(group.sendable_albums, "album")} to Lidarr?`}
                  body={`${plural(group.sendable_songs, "song")} of this reason are in them. ${SEND_ALL_BODY}`}
                  confirmLabel="Send all"
                  disabled={lidarr.sending}
                  onConfirm={() => lidarr.onSendAll(group.reason)}
                >
                  <Send className="size-4" /> {SEND_ALL_LABEL}
                </ConfirmButton>
              )}
              <span>
                {plural(group.total_albums, "album")}, {plural(group.total_songs, "song")}
              </span>
            </span>
          }
        >
          {group.reason}
        </CardTitle>
      </div>
      <ul className="divide-y divide-line">
        {albums.map((album) => (
          <AlbumRow
            key={album.folder_key}
            album={album}
            dismissing={dismissing}
            onDismissSong={onDismissSong}
            onDismissAlbum={onDismissAlbum}
            canDismiss={group.reason !== EMPTY_FILE_REASON}
            lidarr={lidarr}
          />
        ))}
      </ul>
      {more.isError && (
        <div className="border-t border-line px-4 py-2">
          <Status kind="error">{more.error.message}</Status>
        </div>
      )}
      {group.total_albums > albums.length && (
        <div className="flex flex-col items-center gap-1 border-t border-line px-4 py-2 text-center text-sm text-muted">
          Showing {formatCount(albums.length)} of {plural(group.total_albums, "album")}.
          <Button
            size="sm"
            tone="ghost"
            disabled={more.isFetching}
            onClick={() => (wantMore ? void more.fetchNextPage() : setWantMore(true))}
          >
            Show {plural(Math.min(REACQUIRE_PAGE, group.total_albums - albums.length), "more album")}
          </Button>
        </div>
      )}
    </Card>
  );
}

/** One album: its name, how many songs are flagged, how sending it went, and the songs under it when there are several. */
function AlbumRow({
  album,
  dismissing,
  onDismissSong,
  onDismissAlbum,
  canDismiss,
  lidarr,
}: {
  album: Album;
  dismissing: boolean;
  onDismissSong: (songId: string) => void;
  onDismissAlbum: (albumId: string) => void;
  canDismiss: boolean;
  lidarr?: LidarrControls;
}) {
  const [open, setOpen] = useState(false);
  const songsId = useId();
  const [only] = album.songs.length === 1 ? album.songs : [undefined];
  const shown = lidarr ? albumOutcome(songOutcomes(album, lidarr)) : null;
  const name = only ? songLabel(only) : album.name;
  const subtitle = only
    ? [album.name, album.artist, only.source].filter(Boolean).join(" · ")
    : [album.artist, plural(album.songs.length, "song")].filter(Boolean).join(" · ");

  return (
    <li>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-4 py-2 sm:flex-nowrap">
        {only ? (
          <PlayButton song={toPlayable(only)} />
        ) : (
          <button
            type="button"
            className="flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-raised hover:text-text pointer-coarse:size-11"
            aria-expanded={open}
            aria-controls={songsId}
            aria-label={`${open ? "Hide" : "Show"} the songs of ${album.name}`}
            onClick={() => setOpen(!open)}
          >
            <ChevronDown
              className={`size-4 transition-transform duration-base ease-enter ${open ? "" : "-rotate-90"}`}
            />
          </button>
        )}
        <div className="min-w-0 flex-1 basis-3/4 sm:basis-0">
          <p className="truncate">{name}</p>
          <p className="truncate text-xs text-muted" title={only?.path}>
            {subtitle}
          </p>
          {shown?.outcome && (
            <p className="text-xs text-muted">
              {OUTCOME_LABEL[shown.outcome] ?? shown.outcome}
              {shown.detail && `: ${shown.detail}`}
            </p>
          )}
        </div>
        <div className="ml-auto flex shrink-0 items-center">
          {lidarr && albumCanBeSent(shown) && (
            <Button
              size="sm"
              tone="ghost"
              className="shrink-0"
              disabled={lidarr.sending}
              onClick={() => lidarr.onSend(album.album_id)}
              aria-label={`${SEND_LABEL}: ${name}`}
            >
              <Send className="size-4" /> {shown ? "Try again" : SEND_LABEL}
            </Button>
          )}
          {canDismiss && (
            <Button
              size="sm"
              tone="ghost"
              className="shrink-0"
              disabled={dismissing}
              onClick={() => onDismissAlbum(album.album_id)}
              aria-label={`Dismiss ${name}`}
              title="Take the album off this list"
            >
              <Check className="size-4" /> Dismiss
            </Button>
          )}
        </div>
      </div>
      {!only && open && (
        <ul id={songsId} className="divide-y divide-line border-t border-line bg-raised/40">
          {album.songs.map((song) => (
            <SongRow
              key={song.file_id}
              song={song}
              dismissing={dismissing}
              onDismiss={canDismiss ? onDismissSong : undefined}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

/** A song under its album: play it, see its source format, take it off the list on its own. */
function SongRow({
  song,
  dismissing,
  onDismiss,
}: {
  song: Song;
  dismissing: boolean;
  onDismiss?: (songId: string) => void;
}) {
  return (
    <li className="flex flex-wrap items-center gap-x-2 py-2 pl-8 pr-4 sm:flex-nowrap">
      <PlayButton song={toPlayable(song)} />
      <div className="min-w-0 flex-1 basis-3/4 sm:basis-0">
        <p className="truncate">{songLabel(song)}</p>
        <p className="truncate text-xs text-muted" title={song.path}>
          {song.source ?? ""}
        </p>
      </div>
      {onDismiss && (
        <Button
          size="sm"
          tone="ghost"
          className="ml-auto shrink-0"
          disabled={dismissing}
          onClick={() => onDismiss(song.file_id)}
          aria-label={`Dismiss ${songLabel(song)}`}
          title="Take it off this list"
        >
          <Check className="size-4" /> Dismiss
        </Button>
      )}
    </li>
  );
}
