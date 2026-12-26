import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, RefreshCw, Undo2, X } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { SEASONAL_HOW, SEASONAL_INTRO } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { formatCount } from "@/lib/format";
import { useLastPageIfPast } from "@/lib/paging";
import { songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { Button, IconButton } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Checkbox } from "@/ui/Checkbox";
import { Select } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { SearchField } from "@/ui/SearchField";
import { Segmented } from "@/ui/Segmented";
import { Status } from "@/ui/Status";

import { useUndo } from "./undo";

type SeasonalSong = components["schemas"]["SeasonalSongResponse"];
type SeasonInfo = components["schemas"]["SeasonInfoResponse"];
type SeasonName = components["schemas"]["ConfirmAllRequest"]["season"];
type View = "suggested" | "confirmed" | "rejected";
type Source = NonNullable<components["schemas"]["ConfirmAllRequest"]["source"]>;

const VIEWS: readonly View[] = ["suggested", "confirmed", "rejected"];
const VIEW_LABELS: Record<View, string> = { suggested: "To review", confirmed: "Marked", rejected: "Rejected" };
const SOURCE_LABELS: Record<Source, string> = {
  user: "your mark",
  tag: "genre and title or album",
  list: "well-known song",
  text: "title or album",
  genre: "genre only",
};
const PAGE = 50;

function useSeasons() {
  return useQuery({
    queryKey: ["curate", "seasonal", "overview"],
    queryFn: async () => unwrap(await api.GET("/api/web/seasonal")),
  });
}

function useRefresh() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["curate", "seasonal"] });
}

function dates(season: SeasonInfo) {
  return `${season.start} to ${season.end}`;
}

function when(season: SeasonInfo) {
  if (season.in_season) return "In season now";
  return `Starts in ${formatCount(season.days_until_start)} day${season.days_until_start === 1 ? "" : "s"}`;
}

/** Each season: its dates, whether it is on now, and what is marked for it. */
function Seasons() {
  const refresh = useRefresh();
  const overview = useSeasons();
  const keepOut = useMutation({
    mutationFn: async ({ season, kept_out }: { season: SeasonName; kept_out: boolean }) =>
      unwrap(await api.PUT("/api/web/seasonal/seasons/{season}", { params: { path: { season } }, body: { kept_out } })),
    onSettled: refresh,
  });
  const scan = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/seasonal/scan")),
    onSuccess: refresh,
  });
  return (
    <Card>
      <CardTitle
        aside={
          <Button size="sm" tone="action" disabled={scan.isPending} onClick={() => scan.mutate()}>
            <RefreshCw className="size-4" /> Look for seasonal songs
          </Button>
        }
      >
        Seasons
      </CardTitle>
      <p className="text-sm text-muted">{SEASONAL_INTRO}</p>
      <Explain id="curate.seasonal" title="How Nomarr finds seasonal songs">
        {SEASONAL_HOW}
      </Explain>
      {scan.isPending && (
        <Status kind="loading" className="mt-2">
          Reading every song&rsquo;s genre, title, album and artist…
        </Status>
      )}
      {scan.isError && (
        <Status kind="error" className="mt-2">
          {scan.error.message}
        </Status>
      )}
      {scan.isSuccess && (
        <Status kind="done" className="mt-2">
          Read {formatCount(scan.data.songs_read)} songs; the suggestions below are up to date.
        </Status>
      )}
      {overview.isError && (
        <Status kind="error" className="mt-2">
          {overview.error.message}
        </Status>
      )}
      {keepOut.isError && (
        <Status kind="error" className="mt-2">
          {keepOut.error.message}
        </Status>
      )}
      <ul className="mt-3 grid gap-2 sm:grid-cols-2">
        {overview.data?.seasons.map((season) => {
          const marks = overview.data.marks.find((m) => m.season === season.season);
          const suggested = marks?.suggested.reduce((sum, s) => sum + s.songs, 0) ?? 0;
          return (
            <li key={season.season} className="rounded-lg bg-raised p-3">
              <p className="font-medium">
                {season.label} <span className="text-sm text-muted">· {dates(season)}</span>
              </p>
              <p className={season.in_season ? "text-sm text-calm" : "text-sm text-muted"}>{when(season)}</p>
              <p className="mt-1 text-sm">
                {formatCount(season.songs)} marked · {formatCount(suggested)} to review ·{" "}
                {formatCount(marks?.rejected ?? 0)} rejected
              </p>
              <Checkbox
                id={`keep-out-${season.season}`}
                className="mt-1 text-sm"
                label={`Keep ${season.label} out of everyday mixes`}
                checked={
                  keepOut.variables?.season === season.season && keepOut.isPending
                    ? keepOut.variables.kept_out
                    : season.kept_out
                }
                disabled={keepOut.isPending}
                onChange={(event) =>
                  keepOut.mutate({ season: season.season as SeasonName, kept_out: event.target.checked })
                }
              />
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

function SongRow({
  song,
  label,
  view,
  onDecide,
}: {
  song: SeasonalSong;
  label: string;
  view: View;
  onDecide: (song: SeasonalSong, decision: "confirm" | "reject" | "suggest") => void;
}) {
  const undo = useUndo();
  if (undo.isGone(`seasonal:${view}:${song.file_id}`)) return null;
  return (
    <li className="flex items-center gap-2 px-4 py-2">
      <PlayButton song={toPlayable(song)} />
      <div className="min-w-0 flex-1">
        <p className="truncate">
          {songLabel(song)} <span className="text-muted">· {song.artist}</span>
        </p>
        <p className="truncate text-xs text-muted">
          {label} · {SOURCE_LABELS[song.source as Source] ?? song.source}
          {song.reason && ` · ${song.reason}`}
        </p>
      </div>
      {view === "suggested" && (
        <>
          <IconButton label={`Mark ${songLabel(song)} as ${label}`} onClick={() => onDecide(song, "confirm")}>
            <Check className="size-4" />
          </IconButton>
          <IconButton label={`Reject ${songLabel(song)}`} tone="ghostDanger" onClick={() => onDecide(song, "reject")}>
            <X className="size-4" />
          </IconButton>
        </>
      )}
      {view === "confirmed" && (
        <IconButton label={`Unmark ${songLabel(song)}`} tone="ghostDanger" onClick={() => onDecide(song, "reject")}>
          <X className="size-4" />
        </IconButton>
      )}
      {view === "rejected" && (
        <IconButton label={`Review ${songLabel(song)} again`} onClick={() => onDecide(song, "suggest")}>
          <Undo2 className="size-4" />
        </IconButton>
      )}
    </li>
  );
}

/** The review queue: suggestions to accept or reject, the marked songs, and the rejected ones. */
function Queue() {
  const [view, setView] = useState<View>("suggested");
  const [season, setSeason] = useState<"all" | SeasonName>("all");
  const seasons = useSeasons();
  const labelOf = (name: string) => seasons.data?.seasons.find((s) => s.season === name)?.label ?? name;
  const [source, setSource] = useState<"all" | Source>("all");
  const [page, setPage] = useState(0);
  const refresh = useRefresh();
  const undo = useUndo();
  const filter = {
    status: view,
    season: season === "all" ? undefined : season,
    source: source === "all" ? undefined : source,
  };
  const list = useQuery({
    queryKey: ["curate", "seasonal", "songs", filter, page],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/seasonal/songs", {
          params: { query: { ...filter, limit: PAGE, offset: page * PAGE } },
        }),
      ),
  });
  const decide = useMutation({
    mutationFn: async (body: { song_ids: string[]; decision: "confirm" | "reject" | "suggest" }) =>
      unwrap(await api.POST("/api/web/seasonal/decide", { body })),
    onSuccess: refresh,
  });
  const confirmAll = useMutation({
    mutationFn: async (body: { season: SeasonName; source?: Source }) =>
      unwrap(await api.POST("/api/web/seasonal/confirm-all", { body })),
    onSuccess: refresh,
  });
  const onDecide = (song: SeasonalSong, decision: "confirm" | "reject" | "suggest") =>
    undo.schedule(
      `seasonal:${view}:${song.file_id}`,
      `${decision === "confirm" ? "Marked" : decision === "reject" ? "Rejected" : "Put back to review"} ${songLabel(song)}`,
      () => decide.mutateAsync({ song_ids: [song.file_id], decision }),
      true,
    );
  const total = list.data?.total ?? 0;
  useLastPageIfPast(page, setPage, list.data?.total, PAGE);
  const acceptable = view === "suggested" && season !== "all" && total > 0;
  return (
    <Card className="p-0">
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-4">
        <Segmented
          label="Songs to show"
          value={view}
          options={VIEWS}
          labels={VIEW_LABELS}
          onChange={(next) => {
            setView(next);
            setPage(0);
          }}
        />
        <Select
          className="w-44"
          aria-label="Season"
          value={season}
          onChange={(event) => {
            setSeason(event.target.value as "all" | SeasonName);
            setPage(0);
          }}
        >
          <option value="all">Every season</option>
          {seasons.data?.seasons.map((s) => (
            <option key={s.season} value={s.season}>
              {s.label}
            </option>
          ))}
        </Select>
        <Select
          className="w-44"
          aria-label="Evidence"
          value={source}
          onChange={(event) => {
            setSource(event.target.value as "all" | Source);
            setPage(0);
          }}
        >
          <option value="all">Any evidence</option>
          <option value="tag">Genre and title or album</option>
          <option value="list">Well-known song</option>
          <option value="text">Title or album</option>
          <option value="genre">Genre only</option>
          <option value="user">Your mark</option>
        </Select>
        {acceptable && (
          <Button
            size="sm"
            tone="action"
            disabled={confirmAll.isPending}
            onClick={() =>
              undo.schedule(
                `seasonal:all:${season}:${source}`,
                `Marked ${formatCount(total)} songs as ${labelOf(season)}`,
                () => confirmAll.mutateAsync({ season, source: source === "all" ? undefined : source }),
              )
            }
          >
            <Check className="size-4" /> Mark all {formatCount(total)}
          </Button>
        )}
      </div>
      {list.isPending && (
        <div className="px-4 py-3">
          <Status kind="loading">Loading songs…</Status>
        </div>
      )}
      {list.isError && (
        <div className="px-4 py-3">
          <Status kind="error">{list.error.message}</Status>
        </div>
      )}
      {list.isSuccess && list.data.songs.length === 0 && !(page > 0 && total > 0) && (
        <div className="px-4 py-3">
          <Status kind="empty">
            {view === "suggested"
              ? "Nothing to review. Look for seasonal songs to refresh the suggestions."
              : "No songs."}
          </Status>
        </div>
      )}
      <ul className="divide-y divide-line">
        {list.data?.songs.map((song) => (
          <SongRow key={song.file_id} song={song} label={labelOf(song.season)} view={view} onDecide={onDecide} />
        ))}
      </ul>
      {total > PAGE && (
        <div className="flex items-center justify-between border-t border-line px-4 py-2 text-sm text-muted">
          <span>
            {formatCount(page * PAGE + 1)}–{formatCount(Math.min(total, (page + 1) * PAGE))} of {formatCount(total)}
          </span>
          <span className="flex gap-1">
            <Button size="sm" tone="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            <Button size="sm" tone="ghost" disabled={(page + 1) * PAGE >= total} onClick={() => setPage(page + 1)}>
              Next
            </Button>
          </span>
        </div>
      )}
    </Card>
  );
}

/** Mark a song for a season on your own word, whatever its tags say. */
function MarkYourself() {
  const [text, setText] = useState("");
  const deferred = useDeferredValue(text);
  const songs = useSongSearch(deferred, 0);
  const [season, setSeason] = useState<SeasonName>("christmas");
  const seasons = useSeasons();
  const refresh = useRefresh();
  const mark = useMutation({
    mutationFn: async (body: { song_ids: string[]; season: SeasonName }) =>
      unwrap(await api.POST("/api/web/seasonal/decide", { body: { ...body, decision: "mark" } })),
    onSuccess: refresh,
  });
  return (
    <Card>
      <CardTitle>Mark a song yourself</CardTitle>
      <Select
        className="mb-2 w-44"
        aria-label="Season to mark for"
        value={season}
        onChange={(event) => setSeason(event.target.value as SeasonName)}
      >
        {seasons.data?.seasons.map((s) => (
          <option key={s.season} value={s.season}>
            {s.label}
          </option>
        ))}
      </Select>
      <SearchField
        label="Find a song to mark"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Find a song…"
      />
      {songs.isError && <Status kind="error">{songs.error.message}</Status>}
      {deferred && (
        <ul className="mt-2 max-h-56 overflow-y-auto text-sm">
          {songs.data?.files.map((song) => (
            <li key={song.file_id} className="flex items-center gap-1">
              <PlayButton song={toPlayable(song)} />
              <span className="min-w-0 flex-1 truncate px-2 py-1">
                {songLabel(song)} <span className="text-muted">· {song.artist}</span>
              </span>
              <Button
                size="sm"
                tone="ghost"
                disabled={mark.isPending}
                aria-label={`Mark ${songLabel(song)}`}
                onClick={() => mark.mutate({ song_ids: [song.file_id], season })}
              >
                Mark
              </Button>
            </li>
          ))}
        </ul>
      )}
      {mark.isError && (
        <Status kind="error" className="mt-2">
          {mark.error.message}
        </Status>
      )}
      {mark.isSuccess && (
        <Status kind="done" className="mt-2">
          Marked. It is under Marked in the list above.
        </Status>
      )}
    </Card>
  );
}

export function Seasonal() {
  return (
    <>
      <Seasons />
      <Queue />
      <MarkYourself />
    </>
  );
}
