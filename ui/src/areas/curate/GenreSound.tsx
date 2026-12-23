import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, ChevronDown, GitMerge, Minus, Plus, RefreshCw, Trash2, Undo2, X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { SOUND_HOW, SOUND_INTRO } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { cn } from "@/lib/cn";
import { Button } from "@/ui/Button";
import { Card } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";

import { GenreInfo } from "./GenreAbout";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";
import { IndexState } from "@/ui/IndexState";
import { Segmented } from "@/ui/Segmented";

import { useUndo } from "./undo";

type SmallValue = components["schemas"]["SmallGenreValueResponse"];
type SmallSong = components["schemas"]["SmallGenreSongResponse"];
type Telling = components["schemas"]["TellingVoteResponse"];
type Fix = components["schemas"]["GenreFixResponse"];
type FixAlbum = components["schemas"]["AlbumGenreFixesResponse"];
type FixSong = components["schemas"]["SongGenreFixesResponse"];

const PAGE = 30;
/** The most genres one request returns; more only appear as these are dealt with. */
const SMALL_MAX = 200;

/** Shown for a song the index does not hold while the index is still updating (new or moved songs). */
const NOT_IN_INDEX_YET = "Waiting for the sound index to finish updating.";

function percent(share: number) {
  return `${Math.round(share * 100)}%`;
}

function libraryShare(base: number) {
  return base >= 0.01 ? percent(base) : base >= 0.001 ? `${(base * 100).toFixed(1)}%` : "<0.1%";
}

function voteTitle(vote: Telling) {
  return `${vote.votes} of ${vote.voters} sound-alikes; ${libraryShare(vote.base)} of your library`;
}

/** What a song's sound-alikes tell: genres that turn up more than their share of the library predicts. */
function TellingList({ votes }: { votes: Telling[] }) {
  if (votes.length === 0) return <span className="text-sm text-muted">nothing in particular.</span>;
  return (
    <span className="text-sm text-muted">
      {votes.map((vote, i) => (
        <span key={vote.name} title={voteTitle(vote)}>
          {i > 0 && " · "}
          {vote.name}{" "}
          <span className="tabular-nums text-muted">
            {vote.votes}/{vote.voters}
          </span>
        </span>
      ))}
    </span>
  );
}

/** Edits change most lists; refresh them in the background (the row is already gone from view). */
function useCurateRefresh() {
  const queryClient = useQueryClient();
  return () => void queryClient.invalidateQueries({ queryKey: ["curate"] });
}

/** Rows acted on vanish at once instead of waiting for the lists to be recomputed. */
function useHidden() {
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  return {
    has: (key: string) => hidden.has(key),
    hide: (keys: string[]) => setHidden((current) => new Set([...current, ...keys])),
    show: (keys: string[]) =>
      setHidden((current) => {
        const copy = new Set(current);
        for (const key of keys) copy.delete(key);
        return copy;
      }),
  };
}

function useRemove() {
  const refresh = useCurateRefresh();
  return useMutation({
    mutationFn: async ({ tagId, songIds }: { tagId: string; songIds?: string[] }) =>
      unwrap(await api.POST("/api/web/tag-curation/remove", { body: { tag_id: tagId, song_ids: songIds } })),
    onSuccess: refresh,
  });
}

function useKeep() {
  const refresh = useCurateRefresh();
  return useMutation({
    mutationFn: async (body: { kind: "value"; subject: string; song_ids: string[]; kept: boolean }) =>
      unwrap(await api.POST("/api/web/genre-sound/keep", { body })),
    onSuccess: refresh,
  });
}

function Waiting() {
  return (
    <div className="flex justify-center px-4 py-6">
      <Status kind="loading">Comparing your genres with how the songs sound…</Status>
    </div>
  );
}

function ErrorText({ error }: { error: Error | null }) {
  return error ? <Status kind="error">{error.message}</Status> : null;
}

/** The sound index's status, shared by the header and the rows (one request). */
function useSoundIndexStatus() {
  return useQuery({
    queryKey: ["curate", "sound", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/genre-sound/status")),
    refetchInterval: (query) =>
      query.state.data?.building || query.state.data?.stale || query.state.data?.ready === false ? 2000 : false,
  });
}

/** Whether the sound index is up to date; while it is not, a song missing from it may just be new or moved. */
function useSoundIndexSettled() {
  const data = useSoundIndexStatus().data;
  return Boolean(data?.ready && !data.building && !data.error && !data.stale);
}

function SoundIndex() {
  const queryClient = useQueryClient();
  const status = useSoundIndexStatus();
  const rebuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/genre-sound/rebuild")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["curate", "sound"] }),
  });
  const data = status.data;
  const settled = Boolean(data?.ready && !data.building && !data.error && !data.stale);
  // When an update Nomarr started on its own finishes, the lists were read from the old index: read them again.
  const wasSettled = useRef(settled);
  useEffect(() => {
    if (settled && !wasSettled.current) {
      void queryClient.invalidateQueries({
        queryKey: ["curate", "sound"],
        predicate: (query) => query.queryKey[2] !== "status",
      });
    }
    wasSettled.current = settled;
  }, [settled, queryClient]);
  const texts = {
    name: "sound index",
    buildingText: "Comparing every song with every other one (about a minute)…",
    updatingText: "Updating the sound index for new or re-analysed songs…",
    notBuiltText: "",
  };
  return (
    <>
      {!settled && (
        // A build that gave up is a failure, not a power tool: its retry stays in view.
        <IndexState
          {...texts}
          status={data}
          onBuild={data?.error ? () => rebuild.mutate() : undefined}
          pending={rebuild.isPending}
        />
      )}
      {/* Rebuilding is a power tool: it lives behind Advanced, never in the way of the list. */}
      <Advanced id="curate.sound-index" title="Sound index">
        {/* While it is updating, the progress above already says so; here it would only repeat. */}
        {settled && (
          <IndexState {...texts} status={data} onBuild={() => rebuild.mutate()} pending={rebuild.isPending} />
        )}
        {rebuild.isError && <Status kind="error">{rebuild.error.message}</Status>}
      </Advanced>
    </>
  );
}

/**
 * The sound check's explanation and index state, shown above each of its tabs. One line in Simple:
 * everything it says is behind "How the sound check works".
 */
export function SoundHeader({ usage }: { usage?: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="-mt-3">
        <Explain id="curate.sound" title="How the sound check works">
          <p>{SOUND_INTRO}</p>
          {usage && <p className="mt-3">{usage}</p>}
          <p className="mt-3">{SOUND_HOW}</p>
        </Explain>
      </div>
      <SoundIndex />
    </div>
  );
}

function KeptToggle({
  kept,
  count,
  onChange,
  label,
}: {
  kept: boolean;
  count: number;
  onChange: (kept: boolean) => void;
  label: string;
}) {
  if (!kept && count === 0) return null;
  return (
    <Button size="sm" tone="ghost" onClick={() => onChange(!kept)}>
      {kept ? "Back to the list" : `${label} (${formatCount(count)})`}
    </Button>
  );
}

function ShowMore({ total, shown, onMore, what }: { total: number; shown: number; onMore: () => void; what: string }) {
  if (total <= shown) return null;
  return (
    <div className="border-t border-line p-2 text-center">
      <Button size="sm" tone="ghost" onClick={onMore}>
        Show more ({formatCount(total)} {what})
      </Button>
    </div>
  );
}

// ── Genres: what to remove and what to add ─────────────────────

type Direction = "both" | "add" | "remove";

function evidence(fix: Fix) {
  const what = fix.direction === "remove" ? fix.family : fix.genre;
  return `${fix.votes} of ${fix.voters} sound-alikes are ${what}; ${libraryShare(fix.base)} of your library is`;
}

/** Edits from this list refresh the rest of Curate, never this list: nothing moves until you refresh it. */
function useOthersRefresh() {
  const queryClient = useQueryClient();
  return () =>
    void queryClient.invalidateQueries({
      queryKey: ["curate"],
      predicate: (query) => query.queryKey[1] !== "suggestions",
    });
}

/**
 * One suggested genre: click it to apply (with a few seconds to undo), (i) to read what it is,
 * × to stop suggesting it here. In the dismissed view a row starts dismissed, and "Suggest again" brings it back.
 */
function FixPill({ fix, where, dismissedView }: { fix: Fix; where?: string; dismissedView: boolean }) {
  const refresh = useOthersRefresh();
  const undo = useUndo();
  const [restored, setRestored] = useState(false);
  const edit = useMutation({
    mutationFn: async (add: boolean) =>
      unwrap(
        await api.POST(add ? "/api/web/tag-curation/add" : "/api/web/tag-curation/remove", {
          body: { tag_id: fix.tag_id, song_ids: fix.song_ids },
        }),
      ),
    onSuccess: refresh,
  });
  const dismiss = useMutation({
    mutationFn: async (dismissed: boolean) =>
      unwrap(
        await api.POST("/api/web/genre-sound/dismiss", {
          body: { direction: fix.direction, genre: fix.genre, song_ids: fix.song_ids, dismissed },
        }),
      ),
    onSuccess: refresh,
  });
  const busy = edit.isPending || dismiss.isPending;
  const remove = fix.direction === "remove";
  const key = `fix:${dismissedView ? "dismissed" : "suggested"}\u0000${fix.direction}\u0000${fix.tag_id}\u0000${fix.song_ids.join(",")}`;
  const here = where ? ` (${where})` : "";
  if (undo.isGone(key)) return null;

  if (dismissedView) {
    return (
      <span className="inline-flex max-w-full flex-wrap items-center gap-x-2 rounded-2xl bg-raised py-0.5 pr-1 pl-3 text-sm text-muted">
        <span>
          {restored
            ? `Will suggest ${fix.genre} again`
            : `Won't suggest ${remove ? "removing" : "adding"} ${fix.genre}`}
          {where && ` · ${where}`}
        </span>
        {!restored && (
          <Button
            size="sm"
            tone="ghost"
            className="h-6 px-2"
            disabled={busy}
            onClick={() => dismiss.mutate(false, { onSuccess: () => setRestored(true) })}
          >
            <Undo2 className="size-3.5" /> Suggest again
          </Button>
        )}
        {dismiss.isError && <Status kind="error">{dismiss.error.message}</Status>}
      </span>
    );
  }

  return (
    <span className="inline-flex max-w-full flex-wrap items-center gap-x-2 gap-y-0.5">
      <span
        className={cn(
          "motion-pill inline-flex max-w-full items-center rounded-full border text-sm",
          remove ? "border-alert/40 bg-alert/10 text-alert" : "border-dashed border-accent/60 text-accent",
        )}
      >
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            undo.schedule(key, `${remove ? "Removed" : "Added"} ${fix.genre}${here}`, () => edit.mutateAsync(!remove))
          }
          className="inline-flex min-h-7 min-w-0 items-center gap-1 rounded-l-full py-1 pr-1 pl-2.5 hover:brightness-125 disabled:opacity-50"
          title={`${remove ? "Remove" : "Add"} ${fix.genre}${here}. ${evidence(fix)}`}
        >
          {remove ? <Minus className="size-3.5 shrink-0" /> : <Plus className="size-3.5 shrink-0" />}
          <span className="truncate">{fix.genre}</span>
          <span className="shrink-0 tabular-nums opacity-70">
            {fix.votes}/{fix.voters}
          </span>
        </button>
        <GenreInfo genre={fix.genre} />
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            undo.schedule(key, `Won't suggest ${remove ? "removing" : "adding"} ${fix.genre}${here}`, () =>
              dismiss.mutateAsync(true),
            )
          }
          className="mr-0.5 grid size-6 shrink-0 place-items-center rounded-full text-muted hover:bg-raised hover:text-text disabled:opacity-50"
          aria-label={`Don't suggest ${remove ? "removing" : "adding"} ${fix.genre} here`}
          title={`Don't suggest ${remove ? "removing" : "adding"} ${fix.genre} here`}
        >
          <X className="size-3.5" />
        </button>
      </span>
      {where && <span className="whitespace-nowrap text-xs text-muted">{where}</span>}
    </span>
  );
}

function FixSongRow({ song, dismissedView }: { song: FixSong; dismissedView: boolean }) {
  return (
    <li className="flex flex-col gap-1 py-2">
      <div className="flex items-center gap-2">
        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
        <span className="min-w-0 flex-1 truncate">
          {song.title}{" "}
          <span className="text-muted">· {song.genres.map((genre) => genre.name).join(", ") || "no genre"}</span>
        </span>
      </div>
      <div className="ml-8 flex flex-col gap-1.5">
        <span>
          <span className="text-sm text-muted">Sounds like </span>
          <TellingList votes={song.telling} />
        </span>
        {song.fixes.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            {song.fixes.map((fix) => (
              <FixPill key={`${fix.direction}\u0000${fix.genre}`} fix={fix} dismissedView={dismissedView} />
            ))}
          </div>
        )}
      </div>
    </li>
  );
}

function FixAlbumRow({ album, dismissedView }: { album: FixAlbum; dismissedView: boolean }) {
  const [open, setOpen] = useState(album.songs.length <= 3 || album.shared.length === 0);
  const where = (fix: Fix) =>
    fix.song_ids.length >= album.songs_on_album
      ? "whole album"
      : `${formatCount(fix.song_ids.length)} of ${formatCount(album.songs_on_album)} songs`;
  return (
    <li className="flex flex-col gap-2 px-4 py-3">
      <button type="button" className="flex items-start gap-3 text-left" onClick={() => setOpen(!open)}>
        <span className="min-w-0 flex-1">
          <span className="block truncate">{album.album || "No album"}</span>
          <span className="block truncate text-sm text-muted">
            {album.album_artist} · {album.songs.length} of {album.songs_on_album} song
            {album.songs_on_album === 1 ? "" : "s"} listed
          </span>
        </span>
        <ChevronDown className={`mt-1 size-4 shrink-0 text-faint transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {album.shared.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {album.shared.map((fix) => (
            <FixPill
              key={`${fix.direction}\u0000${fix.genre}`}
              fix={fix}
              where={where(fix)}
              dismissedView={dismissedView}
            />
          ))}
        </div>
      )}
      {open && (
        <ul className="divide-y divide-line rounded-lg bg-raised px-3 text-sm">
          {album.songs.map((song) => (
            <FixSongRow key={song.file_id} song={song} dismissedView={dismissedView} />
          ))}
        </ul>
      )}
    </li>
  );
}

const DIRECTIONS: { value: Direction; label: string }[] = [
  { value: "both", label: "All" },
  { value: "remove", label: "Remove" },
  { value: "add", label: "Add" },
];

/** One list of genres to remove and add, clearest first. It is only recomputed on refresh, so rows never move under you. */
export function GenreFixes() {
  const [direction, setDirection] = useState<Direction>("both");
  const [family, setFamily] = useState("");
  const [dismissed, setDismissed] = useState(false);
  const families = useQuery({
    queryKey: ["curate", "sound", "families"],
    queryFn: async () => unwrap(await api.GET("/api/web/genre-sound/family")),
  });
  const list = useInfiniteQuery({
    queryKey: ["curate", "suggestions", direction, family, dismissed],
    queryFn: async ({ pageParam }) =>
      unwrap(
        await api.GET("/api/web/genre-sound/suggestions", {
          params: { query: { limit: PAGE, offset: pageParam, direction, family: family || undefined, dismissed } },
        }),
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((sum, page) => sum + page.albums.length, 0);
      return last.ready && shown < last.total_albums ? shown : undefined;
    },
    // Only an explicit refresh (or coming back to the tab) recomputes the list.
    staleTime: Infinity,
    gcTime: 0,
    refetchInterval: (query) => (query.state.data?.pages[0]?.ready === false ? 3000 : false),
  });
  const first = list.data?.pages[0];
  // Pages are fetched by offset; an album can repeat across pages if the list changed in between.
  const seen = new Set<string>();
  const albums = (list.data?.pages ?? [])
    .flatMap((page) => page.albums)
    .filter((album) => {
      const key = `${album.album_artist}\u0000${album.album}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  if (first?.ready === false) return null;
  return (
    <Card className="p-0">
      <div className="sticky top-16 z-10 flex flex-col gap-3 rounded-t-card border-b border-line bg-surface px-4 py-3 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Segmented
            label="Show"
            value={direction}
            options={DIRECTIONS.map((option) => option.value)}
            labels={Object.fromEntries(DIRECTIONS.map((option) => [option.value, option.label]))}
            onChange={setDirection}
          />
          <Select
            className="h-8 w-52"
            value={family}
            onChange={(event) => setFamily(event.target.value)}
            aria-label="Family"
          >
            <option value="">All families</option>
            {families.data?.map((option) => (
              <option key={option.family} value={option.family}>
                {option.family} ({formatCount(option.songs)})
              </option>
            ))}
          </Select>
          {first && <span className="text-muted">{formatCount(first.total_albums)} albums</span>}
          <span className="flex-1" />
          {first && (dismissed || first.dismissed > 0) && (
            <Button size="sm" tone="ghost" onClick={() => setDismissed(!dismissed)}>
              {dismissed ? "Back to the list" : `Dismissed (${formatCount(first.dismissed)})`}
            </Button>
          )}
          <Button
            size="sm"
            tone="quiet"
            disabled={list.isFetching}
            onClick={() => void list.refetch()}
            title="Recompute the list with your changes"
          >
            <RefreshCw className={cn("size-4", list.isRefetching && "animate-spin")} /> Refresh
          </Button>
        </div>
      </div>
      {!first && list.isError && (
        <div className="px-4 py-6">
          <Status kind="error" next="Press Refresh to try again.">
            {list.error.message}
          </Status>
        </div>
      )}
      {!first && !list.isError && <Waiting />}
      {first && (
        <>
          {dismissed && (
            <p className="border-b border-line px-4 py-2 text-sm text-muted">
              Suggestions you said not to make. Bring one back with “Suggest again”.
            </p>
          )}
          <ul className="divide-y divide-line">
            {albums.map((album) => (
              <FixAlbumRow
                key={`${dismissed}\u0000${album.album_artist}\u0000${album.album}`}
                album={album}
                dismissedView={dismissed}
              />
            ))}
          </ul>
          {albums.length === 0 && (
            <p className="px-4 py-6 text-center text-sm text-muted">
              {dismissed ? "Nothing dismissed." : "Nothing to suggest."}
            </p>
          )}
          {list.hasNextPage && (
            <div className="border-t border-line p-2 text-center">
              <Button
                size="sm"
                tone="ghost"
                disabled={list.isFetchingNextPage}
                onClick={() => void list.fetchNextPage()}
              >
                {list.isFetchingNextPage ? "Loading…" : `Show more (${formatCount(first.total_albums)} albums)`}
              </Button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

// ── Small genres ──────────────────────────────────────────────

function songKey(value: SmallValue, song: SmallSong) {
  return `song:${value.tag_id}\u0000${song.file_id}`;
}

function SmallSongRow({ song, value, targets }: { song: SmallSong; value: SmallValue; targets: string[] }) {
  const indexSettled = useSoundIndexSettled();
  const refresh = useCurateRefresh();
  const undo = useUndo();
  // The song's own sound-alikes first, then the genre's.
  const options = [...new Set([...song.telling.map((vote) => vote.name), ...targets])];
  const [picked, setTarget] = useState(options[0] ?? "");
  const target = options.includes(picked) ? picked : (options[0] ?? "");
  const move = useMutation({
    mutationFn: async (newValue: string) =>
      unwrap(
        await api.POST("/api/web/tag-curation/split", {
          body: { source_tag_id: value.tag_id, song_ids: [song.file_id], new_value: newValue },
        }),
      ),
    onSuccess: refresh,
  });
  const remove = useRemove();
  const busy = move.isPending || remove.isPending;
  const others = song.genres.filter((genre) => genre.name !== value.value);
  return (
    <li className="flex flex-col gap-1 py-2">
      <div className="flex items-center gap-2">
        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
        <span className="min-w-0 flex-1 truncate">
          {song.title}{" "}
          <span className="text-muted">
            · {song.artist}
            {song.album ? ` · ${song.album}` : ""}
          </span>
          {others.length > 0 && (
            <span className="text-muted"> · also {others.map((genre) => genre.name).join(", ")}</span>
          )}
        </span>
      </div>
      <div className="ml-8 flex flex-col gap-1.5">
        {song.voters > 0 ? (
          <span>
            <span className="text-sm text-muted">Sounds like </span>
            <TellingList votes={song.telling} />
          </span>
        ) : (
          <span className="text-sm text-muted">{indexSettled ? "Not analysed yet." : NOT_IN_INDEX_YET}</span>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {options.length > 0 && (
            <>
              <Select
                className="h-8 w-48"
                value={target}
                onChange={(event) => setTarget(event.target.value)}
                aria-label={`Move ${song.title} to`}
              >
                {options.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
              <Button
                size="sm"
                tone="action"
                disabled={!target || busy}
                onClick={() =>
                  undo.schedule(songKey(value, song), `Moved “${song.title}” to ${target}`, () =>
                    move.mutateAsync(target),
                  )
                }
              >
                <ArrowRight className="size-4" /> Move this song
              </Button>
            </>
          )}
          <Button
            size="sm"
            tone="ghostDanger"
            disabled={busy}
            onClick={() =>
              undo.schedule(songKey(value, song), `Removed ${value.value} from “${song.title}”`, () =>
                remove.mutateAsync({ tagId: value.tag_id, songIds: [song.file_id] }),
              )
            }
          >
            <Trash2 className="size-4" /> Remove from this song
          </Button>
        </div>
      </div>
    </li>
  );
}

function SmallValueRow({ value, kept, onGone }: { value: SmallValue; kept: boolean; onGone: () => void }) {
  const indexSettled = useSoundIndexSettled();
  const refresh = useCurateRefresh();
  const undo = useUndo();
  const [open, setOpen] = useState(value.members.length <= 5);
  const [picked, setTarget] = useState(value.values[0]?.tag_id ?? "");
  // The sound-alikes are recomputed after every edit: a pick that dropped out is not what the select shows.
  const target = value.values.some((option) => option.tag_id === picked) ? picked : (value.values[0]?.tag_id ?? "");
  const merge = useMutation({
    mutationFn: async (canonical: string) =>
      unwrap(
        await api.POST("/api/web/tag-curation/merge", {
          body: { source_tag_ids: [value.tag_id], canonical_tag_id: canonical },
        }),
      ),
    onSuccess: refresh,
  });
  const remove = useRemove();
  const keep = useKeep();
  const busy = merge.isPending || remove.isPending || keep.isPending;
  const rowKey = `small:${value.tag_id}`;
  const members = value.members.filter((song) => !undo.isGone(songKey(value, song)));
  const left = value.songs - (value.members.length - members.length);
  if (left <= 0 || undo.isGone(rowKey)) return null;
  const songs = `${formatCount(left)} song${left === 1 ? "" : "s"}`;
  return (
    <li className="flex flex-col gap-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="inline-flex items-center gap-1">
          <span className="font-medium">{value.value}</span>
          <GenreInfo genre={value.value} />
        </span>
        <button
          type="button"
          className="inline-flex items-center gap-x-3 text-left"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <span className="text-sm text-muted">
            {songs} · {value.family}
          </span>
          <ChevronDown className={`size-4 shrink-0 text-faint transition-transform ${open ? "rotate-180" : ""}`} />
        </button>
      </div>
      {value.voters > 0 ? (
        <div>
          <span className="text-sm text-muted">Sounds like </span>
          <TellingList votes={value.values.slice(0, 4)} />
        </div>
      ) : (
        <p className="text-sm text-muted">
          {indexSettled ? "Not analysed yet, so nothing to compare with." : NOT_IN_INDEX_YET}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {!kept && value.values.length > 0 && (
          <>
            <Select
              className="h-8 w-56"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
              aria-label="Merge into"
            >
              {value.values.map((option) => (
                <option key={option.tag_id} value={option.tag_id}>
                  {option.name}
                </option>
              ))}
            </Select>
            <Button
              size="sm"
              tone="action"
              disabled={!target || busy}
              onClick={() =>
                undo.schedule(
                  rowKey,
                  `Merged ${value.value} (${songs}) into ${value.values.find((option) => option.tag_id === target)?.name ?? "the other genre"}`,
                  () => merge.mutateAsync(target),
                )
              }
            >
              <GitMerge className="size-4" /> Merge every song into it
            </Button>
          </>
        )}
        {!kept && (
          <Button
            size="sm"
            tone="ghostDanger"
            disabled={busy}
            onClick={() =>
              undo.schedule(rowKey, `Removed ${value.value} from ${songs}`, () =>
                remove.mutateAsync({ tagId: value.tag_id }),
              )
            }
          >
            <Trash2 className="size-4" /> Remove from every song
          </Button>
        )}
        <Button
          size="sm"
          tone="ghost"
          disabled={busy}
          onClick={() =>
            keep.mutate({ kind: "value", subject: value.value, song_ids: [], kept: !kept }, { onSuccess: onGone })
          }
        >
          {kept ? <Undo2 className="size-4" /> : <Check className="size-4" />} {kept ? "List it again" : "Keep it"}
        </Button>
        <ErrorText error={keep.error} />
      </div>
      {open && !kept && (
        <ul className="divide-y divide-line rounded-lg bg-raised px-3 text-sm">
          {members.map((song) => (
            <SmallSongRow
              key={song.file_id}
              song={song}
              value={value}
              targets={value.values.map((vote) => vote.name)}
            />
          ))}
          {value.songs > value.members.length && (
            <li className="py-2 text-center text-xs text-muted">
              Showing the first {formatCount(value.members.length)} of {formatCount(value.songs)} songs; the rest appear
              as these are dealt with.
            </li>
          )}
        </ul>
      )}
    </li>
  );
}

export function SmallValues() {
  const [shown, setShown] = useState(PAGE);
  const [kept, setKept] = useState(false);
  const hidden = useHidden();
  const values = useQuery({
    queryKey: ["curate", "sound", "small", kept, shown],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/genre-sound/small-values", {
          params: { query: { limit: Math.min(shown, SMALL_MAX), kept } },
        }),
      ),
    // Keep the list on screen while "Show more" or a background refresh loads, but never show the other view's list.
    placeholderData: (previous, previousQuery) => (previousQuery?.queryKey[3] === kept ? previous : undefined),
    // The first request starts the index build; ask again until it answers.
    refetchInterval: (query) => (query.state.data?.ready === false ? 3000 : false),
  });
  if (values.data?.ready === false) return null;
  const data = values.data;
  return (
    <Card className="p-0">
      <div className="z-10 flex flex-wrap items-center gap-3 rounded-t-card sm:sticky sm:top-16 border-b border-line bg-surface px-4 py-3 text-sm text-muted">
        <span className="min-w-0 flex-1">
          {kept
            ? "Genres you kept as they are."
            : "Genres with the fewest songs first. Play the songs, move or remove them one by one, merge the whole genre into one its sound-alikes share, or keep it."}
        </span>
        {data && (
          <KeptToggle
            kept={kept}
            count={data.kept}
            label="Kept"
            onChange={(next) => {
              setKept(next);
              setShown(PAGE);
            }}
          />
        )}
      </div>
      {!data && values.isError && (
        <div className="flex flex-col items-start gap-2 px-4 py-6">
          <Status kind="error" next="Try again.">
            {values.error.message}
          </Status>
          <Button size="sm" tone="quiet" onClick={() => void values.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {!data && !values.isError && <Waiting />}
      {data && (
        <>
          <ul className="divide-y divide-line">
            {data.values
              .filter((value) => !hidden.has(`${kept}\u0000${value.tag_id}`))
              .map((value) => (
                <SmallValueRow
                  key={`${kept}\u0000${value.tag_id}`}
                  value={value}
                  kept={kept}
                  onGone={() => {
                    hidden.hide([`${kept}\u0000${value.tag_id}`]);
                    // Kept and listed again moves it to the other view, where it must show.
                    hidden.show([`${!kept}\u0000${value.tag_id}`]);
                  }}
                />
              ))}
          </ul>
          {data.values.length === 0 && (
            <p className="px-4 py-6 text-center text-sm text-muted">{kept ? "Nothing kept." : "No genres left."}</p>
          )}
          {data.values.length < SMALL_MAX && (
            <ShowMore
              total={data.total}
              shown={data.values.length}
              onMore={() => setShown(Math.min(shown + PAGE, SMALL_MAX))}
              what="genres in all"
            />
          )}
          {data.values.length >= SMALL_MAX && data.total > SMALL_MAX && (
            <p className="px-4 py-2 text-center text-xs text-muted">
              Showing the first {formatCount(SMALL_MAX)}; the rest appear as these are dealt with.
            </p>
          )}
        </>
      )}
    </Card>
  );
}
