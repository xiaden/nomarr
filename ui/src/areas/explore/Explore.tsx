import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { AreaPage } from "@/areas/AreaPage";
import { NO_MUSIC_YET } from "@/copy/areas";
import { INSIGHTS, MOOD_BARS, SEARCH_HELP, TIER_COUNTS } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { token } from "@/lib/cn";
import { useLastPageIfPast } from "@/lib/paging";
import { PAGE_SIZE, type Song, songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { BarList } from "@/ui/BarList";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Explain } from "@/ui/Layers";
import { NoMusicYet, useNoMusicYet } from "@/ui/NoMusicYet";
import { Segmented } from "@/ui/Segmented";
import { Tabs } from "@/ui/Tabs";
import { PlayButton } from "@/ui/PlayButton";

import { MoodBars } from "./MoodBars";
import { moodPairs, rowMoods } from "./moods";
import { LibraryMap } from "./LibraryMap";
import { Relations } from "./Relations";
import { SongPanel } from "./SongPanel";
import { TextSearch } from "./TextSearch";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";
import { SearchField } from "@/ui/SearchField";
import { useThemeVersion } from "@/lib/theme";

/** A song's moods for a list row: each once, strongest tier first (strict in accent, the rest plain). */
function moodChips(song: Song) {
  return rowMoods(song).map(({ mood, tier }) => (
    <span
      key={mood}
      title={`${tier} tier`}
      className={`rounded-full px-2 py-0.5 text-xs ${tier === "strict" ? "bg-accent/10 text-accent" : "bg-raised text-muted"}`}
    >
      {mood}
    </span>
  ));
}

/** Search the library by title, artist or album. */
function ByName() {
  const [text, setText] = useState("");
  const [page, setPage] = useState(0);
  const deferred = useDeferredValue(text);
  const search = useSongSearch(deferred, page);
  const [open, setOpen] = useState<Song | null>(null);
  const total = search.data?.total ?? 0;
  useLastPageIfPast(page, setPage, search.data?.total, PAGE_SIZE);

  return (
    <Card>
      <CardTitle>By name</CardTitle>
      <div>
        <SearchField
          label="Search songs, artists, albums"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setPage(0);
          }}
          placeholder="Search songs, artists, albums…"
        />
        <Explain id="explore.search" title="Search tips">
          {SEARCH_HELP}
        </Explain>
      </div>
      {search.isError && <Status kind="error">{search.error.message}</Status>}
      {search.isLoading && <Status kind="loading">Searching your music…</Status>}
      <ul className="mt-3 divide-y divide-line">
        {search.data?.files.map((song) => (
          <li key={song.file_id} className="flex items-center pl-2">
            <PlayButton song={toPlayable(song)} />
            <button
              type="button"
              onClick={() => setOpen(song)}
              className="flex min-w-0 flex-1 items-center gap-3 py-2.5 pl-2 pr-4 text-left hover:bg-raised"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate">{songLabel(song)}</span>
                <span className="block truncate text-sm text-muted">
                  {[song.artist, song.album].filter(Boolean).join(" · ")}
                </span>
                <span className="mt-1 flex flex-wrap gap-1 sm:hidden">{moodChips(song)}</span>
              </span>
              <span className="hidden flex-wrap justify-end gap-1 sm:flex">{moodChips(song)}</span>
            </button>
          </li>
        ))}
        {search.isSuccess && total === 0 && <li className="px-4 py-6 text-center text-muted">Nothing matches that.</li>}
      </ul>
      {total > PAGE_SIZE && (
        <div className="mt-3 flex items-center justify-center gap-3 text-sm text-muted">
          <Button
            size="sm"
            tone="ghost"
            aria-label="Previous page"
            disabled={page === 0}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeft className="size-4" />
          </Button>
          {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {formatCount(total)}
          <Button
            size="sm"
            tone="ghost"
            aria-label="Next page"
            disabled={(page + 1) * PAGE_SIZE >= total}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRight className="size-4" />
          </Button>
        </div>
      )}
      <SongPanel song={open} onClose={() => setOpen(null)} />
    </Card>
  );
}

/**
 * Name search and search by sound side by side; they end in the same kind of list. On a phone search by sound comes
 * first, because the list of names under the other one is long.
 */
function FindSongs() {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-2 lg:items-start">
      <div className="flex min-w-0 flex-col gap-5 lg:order-2">
        <TextSearch />
      </div>
      <ByName />
    </div>
  );
}

function Charts() {
  useThemeVersion(); // re-render on theme change so token() colours follow
  const overview = useQuery({
    queryKey: ["insights", "overview"],
    queryFn: async () => unwrap(await api.GET("/api/web/analytics/collection-overview")),
  });
  const [tier, setTier] = useState<"strict" | "regular" | "loose">("regular");
  const moods = useQuery({
    queryKey: ["insights", "mood-tier-counts"],
    queryFn: async () => unwrap(await api.GET("/api/web/analytics/mood-tier-counts")),
  });
  const stats = overview.data?.stats;
  const hours = stats ? Math.round(stats.total_duration_ms / 3_600_000) : 0;
  const years = [...(overview.data?.year_distribution ?? [])].sort((a, b) => Number(a.year) - Number(b.year));

  return (
    <>
      {stats && (
        <div className="grid grid-cols-3 gap-3">
          {[
            ["Songs", formatCount(stats.file_count)],
            ["Hours of music", formatCount(hours)],
            ["On disk", `${(stats.total_file_size_bytes / 1e9).toFixed(1)} GB`],
          ].map(([label, value]) => (
            <Card key={label} className="p-4">
              <p className="text-sm text-muted">{label}</p>
              <p className="text-2xl font-semibold">{value}</p>
            </Card>
          ))}
        </div>
      )}
      <Card>
        <CardTitle>Moods across your library</CardTitle>
        <Segmented
          label="Mood tier"
          value={tier}
          options={["strict", "regular", "loose"] as const}
          onChange={setTier}
        />
        <p className="mb-3 mt-2 text-sm text-muted">
          {TIER_COUNTS[tier]} {MOOD_BARS}
        </p>
        {moods.isLoading && <Status kind="loading">Counting moods…</Status>}
        {moods.isError && <Status kind="error">{moods.error.message}</Status>}
        {moods.data && stats && (
          <MoodBars pairs={moodPairs(moods.data.mood_tier_counts ?? [], tier)} songs={stats.file_count} />
        )}
        <Explain id="explore.insights">{INSIGHTS}</Explain>
      </Card>
      <Card>
        <CardTitle>Genres</CardTitle>
        <BarList
          items={(overview.data?.genre_distribution ?? [])
            .slice(0, 15)
            .map((item) => ({ label: item.genre, value: item.count }))}
        />
      </Card>
      {years.length > 1 && (
        <Card>
          <CardTitle>Years</CardTitle>
          <div className="h-48">
            <ResponsiveContainer>
              <BarChart data={years}>
                <XAxis dataKey="year" stroke={token("muted")} fontSize={12} tickLine={false} />
                <YAxis stroke={token("muted")} fontSize={12} tickLine={false} allowDecimals={false} width={30} />
                <Tooltip
                  cursor={{ fill: "var(--raised)" }}
                  contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)" }}
                />
                <Bar dataKey="count" fill={token("accent")} radius={[3, 3, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
      <Relations />
    </>
  );
}

export function Explore() {
  if (useNoMusicYet())
    return (
      <AreaPage area="explore" wide>
        <NoMusicYet>{NO_MUSIC_YET.explore}</NoMusicYet>
      </AreaPage>
    );
  return (
    <AreaPage area="explore" wide>
      <Tabs
        tabs={[
          { value: "map", label: "Map", content: <LibraryMap /> },
          { value: "songs", label: "Find songs", content: <FindSongs /> },
          { value: "charts", label: "Charts", content: <Charts /> },
        ]}
      />
    </AreaPage>
  );
}
