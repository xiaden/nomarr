import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { AreaPage } from "@/areas/AreaPage";
import { INSIGHTS, SEARCH_HELP } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { token } from "@/lib/cn";
import { PAGE_SIZE, type Song, songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { BarList } from "@/ui/BarList";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Explain } from "@/ui/Layers";
import { Segmented } from "@/ui/Segmented";
import { Tabs } from "@/ui/Tabs";
import { PlayButton } from "@/ui/PlayButton";

import { rowMoods } from "./moods";
import { LibraryMap } from "./LibraryMap";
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

function YourMusic() {
  const [text, setText] = useState("");
  const [page, setPage] = useState(0);
  const deferred = useDeferredValue(text);
  const search = useSongSearch(deferred, page);
  const [open, setOpen] = useState<Song | null>(null);
  const total = search.data?.total ?? 0;

  return (
    <>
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
      <ul className="divide-y divide-line rounded-card bg-surface">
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
        <div className="flex items-center justify-center gap-3 text-sm text-muted">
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
    </>
  );
}

function Collection() {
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
  const moodItems = (moods.data?.mood_tier_counts ?? [])
    .map((item) => ({ label: item.mood, value: item[tier] }))
    .filter((item) => item.value > 0)
    .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label))
    .slice(0, 15);
  const stats = overview.data?.stats;
  const hours = stats ? Math.round(stats.total_duration_ms / 3_600_000) : 0;
  const years = (overview.data?.year_distribution ?? [])
    .filter((item) => Number(item.year) > 1000)
    .sort((a, b) => Number(a.year) - Number(b.year));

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
          className="mb-3"
        />
        {moods.isLoading && <Status kind="loading">Counting moods…</Status>}
        {moods.isError && <Status kind="error">{moods.error.message}</Status>}
        <BarList items={moodItems} />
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
          <CardTitle>Release years</CardTitle>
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
    </>
  );
}

export function Explore() {
  return (
    <AreaPage area="explore">
      <Tabs
        tabs={[
          { value: "music", label: "Your music", content: <YourMusic /> },
          { value: "sound", label: "By sound", content: <TextSearch /> },
          { value: "collection", label: "Collection", content: <Collection /> },
          { value: "map", label: "Library map", content: <LibraryMap /> },
        ]}
      />
    </AreaPage>
  );
}
