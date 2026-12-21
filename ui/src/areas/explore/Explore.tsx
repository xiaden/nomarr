import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useDeferredValue, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { AreaPage } from "@/areas/AreaPage";
import { INSIGHTS, SEARCH_HELP } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { token } from "@/lib/cn";
import { moodsOf, PAGE_SIZE, type Song, useSongSearch } from "@/lib/songs";
import { BarList } from "@/ui/BarList";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Explain } from "@/ui/Layers";
import { Tabs } from "@/ui/Tabs";
import { PlayButton } from "@/ui/PlayButton";

import { SongPanel } from "./SongPanel";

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
        <label className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 focus-within:border-accent">
          <Search className="size-4 text-faint" />
          <input
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              setPage(0);
            }}
            placeholder="Search songs, artists, albums…"
            className="h-11 w-full bg-transparent outline-none"
          />
        </label>
        <Explain id="explore.search" title="Search tips">
          {SEARCH_HELP}
        </Explain>
      </div>
      {search.isError && <p className="text-alert">{search.error.message}</p>}
      <ul className="divide-y divide-line rounded-card border border-line bg-surface">
        {search.data?.files.map((song) => (
          <li key={song.file_id} className="flex items-center pl-2">
            <PlayButton
              song={{
                fileId: song.file_id,
                title: song.title ?? song.path.split("/").pop() ?? "",
                artist: song.artist,
              }}
            />
            <button
              type="button"
              onClick={() => setOpen(song)}
              className="flex min-w-0 flex-1 items-center gap-3 py-2.5 pl-2 pr-4 text-left hover:bg-raised"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate">{song.title ?? song.path.split("/").pop()}</span>
                <span className="block truncate text-sm text-muted">
                  {[song.artist, song.album].filter(Boolean).join(" · ")}
                </span>
              </span>
              <span className="hidden flex-wrap justify-end gap-1 sm:flex">
                {moodsOf(song, "strict")
                  .slice(0, 3)
                  .map((mood) => (
                    <span key={mood} className="rounded-full bg-accent/15 px-2 py-0.5 text-xs text-accent">
                      {mood}
                    </span>
                  ))}
              </span>
            </button>
          </li>
        ))}
        {search.isSuccess && total === 0 && <li className="px-4 py-6 text-center text-muted">Nothing matches that.</li>}
      </ul>
      {total > PAGE_SIZE && (
        <div className="flex items-center justify-center gap-3 text-sm text-muted">
          <Button size="sm" tone="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>
            <ChevronLeft className="size-4" />
          </Button>
          {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} of {total.toLocaleString()}
          <Button size="sm" tone="ghost" disabled={(page + 1) * PAGE_SIZE >= total} onClick={() => setPage(page + 1)}>
            <ChevronRight className="size-4" />
          </Button>
        </div>
      )}
      <SongPanel song={open} onClose={() => setOpen(null)} />
    </>
  );
}

function Collection() {
  const overview = useQuery({
    queryKey: ["insights", "overview"],
    queryFn: async () => unwrap(await api.GET("/api/web/analytics/collection-overview")),
  });
  const moods = useQuery({
    queryKey: ["insights", "moods"],
    queryFn: async () => unwrap(await api.GET("/api/web/analytics/mood-distribution")),
  });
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
            ["Songs", stats.file_count.toLocaleString()],
            ["Hours of music", hours.toLocaleString()],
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
        <BarList
          items={(moods.data?.mood_distribution ?? [])
            .slice(0, 15)
            .map((item) => ({ label: item.mood, value: item.count }))}
        />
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
                <XAxis dataKey="year" stroke={token("faint")} fontSize={11} tickLine={false} />
                <YAxis stroke={token("faint")} fontSize={11} tickLine={false} allowDecimals={false} width={30} />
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
    <AreaPage title="Explore" blurb="Browse, search, and find music that sounds alike">
      <Tabs
        tabs={[
          { value: "music", label: "Your music", content: <YourMusic /> },
          { value: "collection", label: "Collection", content: <Collection /> },
        ]}
      />
    </AreaPage>
  );
}
