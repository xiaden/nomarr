import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import {
  TEXT_SEARCH_FORM_CHANGED,
  TEXT_SEARCH_HOME_LINK,
  TEXT_SEARCH_HOW,
  TEXT_SEARCH_INTRO,
  TEXT_SEARCH_NEEDS_MODEL,
  TEXT_SEARCH_NOT_READY,
  textSearchFewerForMood,
  textSearchPartial,
  textSearchResultsFor,
} from "@/copy/explore";
import { matchNote } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { useTextSearchStatus } from "@/lib/textSearch";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { DownloadPlaylist } from "@/ui/DownloadPlaylist";
import { Explain } from "@/ui/Layers";
import { SearchField } from "@/ui/SearchField";
import { SongList } from "@/ui/SongList";
import { Status } from "@/ui/Status";

type Mood = NonNullable<components["schemas"]["TextSearchRequest"]["mood"]>;

const MOODS: Mood[] = ["happy", "sad", "aggressive", "relaxed", "party", "danceable"];
const LIMITS = [25, 50, 100, 200, 500];

/** One sentence on the card when search cannot answer for every song yet, linking to where the work is shown. */
function HomeSentence({ children }: { children: string }) {
  return (
    <p className="mt-3 text-sm text-muted">
      {children}{" "}
      <Link to="/?step=search" className="text-accent underline underline-offset-2">
        {TEXT_SEARCH_HOME_LINK}
      </Link>
      .
    </p>
  );
}

export function TextSearch() {
  const status = useTextSearchStatus();
  const [text, setText] = useState("");
  const [limit, setLimit] = useState(50);
  const [mood, setMood] = useState<Mood | "">("");
  const search = useMutation({
    mutationFn: async (request: { query: string; limit: number; mood: Mood | null }) =>
      unwrap(await api.POST("/api/web/text-search", { body: request })),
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
        {installed && status.data && !status.data.ready && <HomeSentence>{TEXT_SEARCH_NOT_READY}</HomeSentence>}
        {installed && status.data?.ready && status.data.missing + status.data.unreadable > 0 && (
          <HomeSentence>
            {textSearchPartial(status.data.with_vector, status.data.missing + status.data.unreadable)}
          </HomeSentence>
        )}
        <Explain id="explore.text-search" title="How does it work?">
          {TEXT_SEARCH_HOW}
        </Explain>
        <div className="mt-3">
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
        </div>
        {search.isError && (
          <Status kind="error" className="mt-3">
            {search.error.message}
          </Status>
        )}
      </Card>

      {songs && (
        <Card>
          <CardTitle>{songs.length} songs</CardTitle>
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
            <>
              <SongList
                songs={songs.map((song) => ({
                  fileId: song.file_id,
                  title: song.title,
                  artist: song.artist,
                  note: matchNote(song.score),
                }))}
                label="Songs that match the words"
              />
              <DownloadPlaylist
                fileIds={songs.map((song) => song.file_id)}
                defaultName={searched?.query.slice(0, 60) || "Text search"}
              />
            </>
          )}
        </Card>
      )}
    </>
  );
}
