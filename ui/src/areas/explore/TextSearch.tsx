import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import {
  TEXT_SEARCH_ABOUT_TO_START,
  TEXT_SEARCH_FORM_CHANGED,
  TEXT_SEARCH_GAVE_UP,
  TEXT_SEARCH_HOW,
  TEXT_SEARCH_INTRO,
  TEXT_SEARCH_NEEDS_MODEL,
  TEXT_SEARCH_NO_ANALYSED,
  TEXT_SEARCH_RETRY_WAITING,
  TEXT_SEARCH_VECTORS,
  textSearchFailed,
  textSearchFewerForMood,
  textSearchNotStarted,
  textSearchPartial,
  textSearchResultsFor,
  textSearchStoppedNone,
  textSearchStoppedPanel,
  textSearchUnreadable,
  textSearchUpdatesByItself,
  textSearchWaitingForAnalysis,
} from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { download } from "@/lib/playlists";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { IndexState } from "@/ui/IndexState";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { SearchField } from "@/ui/SearchField";
import { Status } from "@/ui/Status";

import { type TextSearchState, textSearchState } from "./textSearchState";

type Mood = NonNullable<components["schemas"]["TextSearchRequest"]["mood"]>;

const MOODS: Mood[] = ["happy", "sad", "aggressive", "relaxed", "party", "danceable"];
const LIMITS = [25, 50, 100, 200, 500];
/** The most songs one playlist file takes (the playlist endpoint's own limit). */
const PLAYLIST_MAX = 200;
/** How often the status is read while a run works, and while text search cannot answer yet. */
const TEXT_SEARCH_POLL_RUNNING_MS = 2000;
const TEXT_SEARCH_POLL_IDLE_MS = 10_000;

type VectorStatus = components["schemas"]["TextSearchStatus"];

/** The Build and Stop calls, shared by the card and the Song vectors panel. */
function useVectorWork() {
  const queryClient = useQueryClient();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["text-search", "status"] });
  const build = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/text-search/backfill")),
    onSuccess: refresh,
  });
  const stop = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/text-search/backfill/stop")),
    onSuccess: refresh,
  });
  return { build, stop };
}

/** Whether a status poll can still learn something new: before a first Build, only the arrival of a first vector. */
function pollsSlowly(data: VectorStatus | undefined): boolean {
  if (!data?.installed) return false;
  // Before a first Build nothing starts by itself, so waiting songs change nothing. A Build in this page
  // refreshes the status itself and the poll then follows the run.
  if (data.build.mode === "not_started") return data.missing === 0 && !data.ready;
  return !data.ready || data.build.waiting_retry || data.missing > 0 || data.unreadable > 0;
}

/** What the panel says about songs that are still without a vector, in the state they are in. */
function panelText(status: VectorStatus, state: TextSearchState): string | undefined {
  const unreadable = status.unreadable > 0 ? ` ${textSearchUnreadable(status.unreadable)}` : "";
  switch (state) {
    case "not-started":
      return textSearchNotStarted(status.missing);
    case "stopped":
      return textSearchStoppedPanel(status.missing);
    case "updating-by-itself":
      return `${textSearchUpdatesByItself(status.missing)}${unreadable}`;
    case "only-unreadable":
      return textSearchUnreadable(status.unreadable);
    case "about-to-start":
      return "Nomarr is about to start making the song vectors.";
    case "none-analysed":
      return "No song has its vector yet. Nomarr makes them once songs are analysed.";
    default:
      return undefined;
  }
}

/** Whether the song vectors are ready, and the power tools that start or stop making them. */
function Vectors({ status, work }: { status: VectorStatus | undefined; work: ReturnType<typeof useVectorWork> }) {
  if (!status?.installed) return null;
  const { build, stop } = work;
  const state = textSearchState(status);
  const waiting = state === "waiting-for-analysis";
  const running = state === "running";
  const text = panelText(status, state);
  const view = {
    ready: status.ready,
    building: running,
    stale: !running && (status.missing > 0 || status.unreadable > 0),
    // A person's Stop is the current state, and with nothing missing an older failure says nothing.
    error: state === "stopped" || status.missing === 0 ? null : status.build.error,
    gave_up: status.build.gave_up && status.missing > 0,
    done: status.build.done,
    total: status.build.total,
    songs: status.with_vector,
  };
  return (
    <Advanced id="explore.text-search-vectors" title="Song vectors">
      {waiting ? (
        <Status kind="empty">{textSearchWaitingForAnalysis(status.build.done, status.build.total)}</Status>
      ) : (
        <IndexState
          name="song vectors"
          plural
          buildLabel="Build"
          status={view}
          onBuild={() => build.mutate()}
          pending={build.isPending}
          buildingText="Making the song vectors…"
          updatingText="Making the vectors of songs that don't have one yet…"
          notBuiltText={text}
          staleText={text}
        />
      )}
      {(running || waiting) && (
        <Button size="sm" className="mt-2" onClick={() => stop.mutate()} disabled={stop.isPending}>
          Stop
        </Button>
      )}
      <WorkError work={work} />
      <Explain id="explore.text-search-vectors" title="What are song vectors?">
        {TEXT_SEARCH_VECTORS}
      </Explain>
    </Advanced>
  );
}

/** Why a Build or Stop press did nothing, beside the button that was pressed. */
function WorkError({ work }: { work: ReturnType<typeof useVectorWork> }) {
  const error = work.build.error ?? work.stop.error;
  if (!error) return null;
  return (
    <Status kind="error" className="mt-2">
      {error.message}
    </Status>
  );
}

/** Build on the card itself, for states whose sentence tells the person to press it. */
function BuildButton({ work }: { work: ReturnType<typeof useVectorWork> }) {
  return (
    <Button size="sm" onClick={() => work.build.mutate()} disabled={work.build.isPending}>
      Build
    </Button>
  );
}

/** The one sentence on the card while no song can be found yet, true for the state the vectors are in. */
function NotReady({ status, work }: { status: VectorStatus; work: ReturnType<typeof useVectorWork> }) {
  return (
    <>
      <NotReadySentence status={status} work={work} />
      <WorkError work={work} />
    </>
  );
}

function NotReadySentence({ status, work }: { status: VectorStatus; work: ReturnType<typeof useVectorWork> }) {
  const state = textSearchState(status);
  const { build } = status;
  switch (state) {
    case "running":
      return (
        <Status kind="loading" className="mt-3">
          {`Making the song vectors (${build.done} of ${build.total})…`}
        </Status>
      );
    case "waiting-for-analysis":
      return (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Status kind="empty">{textSearchWaitingForAnalysis(build.done, build.total)}</Status>
          <Button size="sm" onClick={() => work.stop.mutate()} disabled={work.stop.isPending}>
            Stop
          </Button>
        </div>
      );
    case "not-started":
      return (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Status kind="empty">{textSearchNotStarted(status.missing)}</Status>
          <BuildButton work={work} />
        </div>
      );
    case "stopped":
      return (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Status kind="empty">{textSearchStoppedNone(status.missing)}</Status>
          <BuildButton work={work} />
        </div>
      );
    case "gave-up":
    case "waiting-retry":
      return (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Status kind="error" next={state === "gave-up" ? TEXT_SEARCH_GAVE_UP : TEXT_SEARCH_RETRY_WAITING}>
            {textSearchFailed(build.error ?? "no reason was given.")}
          </Status>
          {state === "gave-up" && (
            <Button size="sm" onClick={() => work.build.mutate()} disabled={work.build.isPending}>
              Try again
            </Button>
          )}
        </div>
      );
    case "only-unreadable":
      return (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Status kind="empty">{textSearchUnreadable(status.unreadable)}</Status>
          <BuildButton work={work} />
        </div>
      );
    case "none-analysed":
      return (
        <Status kind="empty" className="mt-3">
          {TEXT_SEARCH_NO_ANALYSED}
        </Status>
      );
    default:
      return (
        <Status kind="loading" className="mt-3">
          {TEXT_SEARCH_ABOUT_TO_START}
        </Status>
      );
  }
}

export function TextSearch() {
  const status = useQuery({
    queryKey: ["text-search", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/text-search/status")),
    // Quickly while a run works; slowly while text search cannot answer yet, a retry waits, songs still wait for
    // their vector, or unreadable songs are due to be tried again (after a day, by an automatic run).
    // Before a first Build the poll stops once nothing can change by itself (see pollsSlowly).
    refetchInterval: (query) => {
      const data = query.state.data;
      if (data?.build.running) return TEXT_SEARCH_POLL_RUNNING_MS;
      // Songs still to make after a run ended: the next automatic run starts by itself, so the sentence must follow.
      return pollsSlowly(data) ? TEXT_SEARCH_POLL_IDLE_MS : false;
    },
  });
  const work = useVectorWork();
  const [text, setText] = useState("");
  const [limit, setLimit] = useState(50);
  const [mood, setMood] = useState<Mood | "">("");
  const search = useMutation({
    mutationFn: async (request: { query: string; limit: number; mood: Mood | null }) =>
      unwrap(await api.POST("/api/web/text-search", { body: request })),
  });
  const playlist = useMutation({
    mutationFn: async (name: string) => {
      const ids = (search.data?.songs ?? []).slice(0, PLAYLIST_MAX).map((song) => song.file_id);
      return unwrap(
        await api.POST("/api/web/navidrome/playlist/static", { body: { file_ids: ids, playlist_name: name } }),
      );
    },
    onSuccess: (data) => download(`${data.playlist_name}.m3u`, data.m3u_content, "audio/x-mpegurl"),
  });
  const installed = status.data?.installed ?? true;
  const canSearch = installed && status.data?.ready !== false && text.trim().length > 0 && !search.isPending;
  const songs = search.data?.songs;
  const searched = search.variables;
  const formChanged =
    searched !== undefined &&
    (searched.query !== text.trim() || searched.limit !== limit || searched.mood !== (mood || null));

  return (
    <>
      <Card>
        <CardTitle>Search by sound</CardTitle>
        <p className="mb-4 text-sm text-muted">{TEXT_SEARCH_INTRO}</p>
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSearch) search.mutate({ query: text.trim(), limit, mood: mood || null });
          }}
        >
          <SearchField
            className="min-w-0 flex-1"
            label="Describe the music"
            value={text}
            maxLength={500}
            onChange={(event) => setText(event.target.value)}
            placeholder="Rainy late-night jazz…"
          />
          <Button type="submit" tone="primary" className="shrink-0 whitespace-nowrap" disabled={!canSearch}>
            {search.isPending ? "Searching…" : "Search"}
          </Button>
        </form>
        {!installed && (
          <Status kind="empty" className="mt-3">
            {TEXT_SEARCH_NEEDS_MODEL}
          </Status>
        )}
        {installed &&
          status.data &&
          (!status.data.ready || ["gave-up", "not-started"].includes(textSearchState(status.data))) && (
            <NotReady status={status.data} work={work} />
          )}
        {installed && status.data?.ready && ["stopped", "not-started"].includes(textSearchState(status.data)) && (
          <p className="mt-3 text-sm text-muted">
            {textSearchPartial(status.data.with_vector, status.data.missing + status.data.unreadable)}
          </p>
        )}
        {installed && status.data?.ready && status.data.build.running && (
          <p className="mt-3 text-sm text-muted">
            {status.data.build.waiting_for_analysis
              ? `${textSearchWaitingForAnalysis(status.data.build.done, status.data.build.total)} Songs without a vector can’t be found yet.`
              : `Still making song vectors (${status.data.build.done} of ${status.data.build.total}): songs not done yet can’t be found.`}
          </p>
        )}
        <Explain id="explore.text-search" title="How does it work?">
          {TEXT_SEARCH_HOW}
        </Explain>
        <Advanced id="explore.text-search" title="Results and filters">
          <div className="flex flex-wrap items-center gap-2">
            <Select
              className="w-40"
              aria-label="How many songs"
              value={limit}
              onChange={(event) => setLimit(Number(event.target.value))}
            >
              {LIMITS.map((count) => (
                <option key={count} value={count}>
                  {count} songs
                </option>
              ))}
            </Select>
            <Select
              className="w-48"
              aria-label="Only songs with this mood"
              value={mood}
              onChange={(event) => setMood(event.target.value as Mood | "")}
            >
              <option value="">Any mood</option>
              {MOODS.map((name) => (
                <option key={name} value={name}>
                  Only {name} songs
                </option>
              ))}
            </Select>
          </div>
        </Advanced>
        <Vectors status={status.data} work={work} />
        {search.isError && (
          <Status kind="error" className="mt-3">
            {search.error.message}
          </Status>
        )}
      </Card>

      {songs && (
        <Card>
          <CardTitle
            aside={
              songs.length > 0 && (
                <Button
                  size="sm"
                  onClick={() => playlist.mutate(searched?.query.slice(0, 60) || "Text search")}
                  disabled={playlist.isPending}
                >
                  <Download className="size-4" /> Make a playlist from these
                </Button>
              )
            }
          >
            {songs.length} songs
          </CardTitle>
          {searched && <p className="mb-2 text-sm text-muted">{textSearchResultsFor(searched.query, searched.mood)}</p>}
          {formChanged && <p className="mb-2 text-sm text-muted">{TEXT_SEARCH_FORM_CHANGED}</p>}
          {searched?.mood && songs.length > 0 && songs.length < searched.limit && (
            <p className="mb-2 text-sm text-muted">
              {textSearchFewerForMood(songs.length, searched.limit, searched.mood)}
            </p>
          )}
          {songs.length === 0 ? (
            <p className="text-sm text-muted">Nothing matched. Try other words, or remove the mood filter.</p>
          ) : (
            <table className="w-full text-sm">
              <tbody className="divide-y divide-line">
                {songs.map((song, index) => (
                  <tr key={song.file_id}>
                    <td className="w-8 py-1.5 text-muted">{index + 1}</td>
                    <td className="py-1.5">
                      <span className="flex items-center gap-1">
                        <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
                        {song.title}
                      </span>
                    </td>
                    <td className="py-1.5 text-muted">{song.artist}</td>
                    <td className="py-1.5 text-right tabular-nums text-muted">{song.score.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {songs.length > PLAYLIST_MAX && (
            <p className="mt-2 text-sm text-muted">A playlist file takes the first {PLAYLIST_MAX} songs.</p>
          )}
          {playlist.isError && (
            <Status kind="error" className="mt-2">
              {playlist.error.message}
            </Status>
          )}
        </Card>
      )}
    </>
  );
}
