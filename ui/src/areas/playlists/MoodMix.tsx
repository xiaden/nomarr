import { useMutation, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { MOOD_MIX_HOW, MOOD_MIX_INTRO } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { useSongSearch } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";

type Mood = components["schemas"]["MoodMixStatus"]["moods"][number];

export function MoodMix() {
  const status = useQuery({
    queryKey: ["mood-mix", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/mood-mix/status")),
  });
  const [text, setText] = useState("");
  const deferred = useDeferredValue(text);
  const songs = useSongSearch(deferred, 0);
  const [seed, setSeed] = useState<{ fileId: string; label: string }>();
  const [mood, setMood] = useState<Mood>("happy");
  const mix = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/web/mood-mix", { body: { file_id: seed!.fileId, mood, count: 50 } })),
  });

  return (
    <>
      <Card>
        <CardTitle>Mood mix</CardTitle>
        <p className="mb-4 text-sm text-muted">{MOOD_MIX_INTRO}</p>
        <label className="flex items-center gap-2 rounded-lg border border-line bg-bg px-3 focus-within:border-accent">
          <Search className="size-4 text-faint" />
          <input
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Find a seed song…"
            className="h-10 w-full bg-transparent outline-none"
          />
        </label>
        {deferred && (
          <ul className="mt-3 max-h-64 overflow-y-auto text-sm">
            {songs.data?.files.map((song) => {
              const label = `${song.title ?? song.path.split("/").pop()} · ${song.artist ?? ""}`;
              return (
                <li key={song.file_id} className="flex items-center gap-1">
                  <PlayButton
                    song={{
                      fileId: song.file_id,
                      title: song.title ?? song.path.split("/").pop() ?? "",
                      artist: song.artist,
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => setSeed({ fileId: song.file_id, label })}
                    className={`w-full truncate rounded px-2 py-1 text-left hover:bg-raised ${song.file_id === seed?.fileId ? "text-accent" : ""}`}
                  >
                    {label}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center">
          <span className="min-w-0 flex-1 truncate text-sm">
            {seed ? <>Seed: {seed.label}</> : <span className="text-faint">No seed song picked yet</span>}
          </span>
          <Select value={mood} onChange={(event) => setMood(event.target.value as Mood)} aria-label="Mood">
            {(status.data?.moods ?? ["happy"]).map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </Select>
          <Button
            tone="primary"
            disabled={!seed || status.data?.ready === false || mix.isPending}
            onClick={() => mix.mutate()}
          >
            {mix.isPending ? "Mixing…" : "Make mix"}
          </Button>
        </div>
        {status.data?.ready === false && (
          <p className="mt-2 text-sm text-muted">
            The mood mix index isn't built yet. Build the mood index in Research &rarr; Moods, then come back.
          </p>
        )}
        <Explain id="playlists.mood-mix" title="How does it work?">
          {MOOD_MIX_HOW}
        </Explain>
        {mix.isError && <p className="mt-2 text-sm text-alert">{mix.error.message}</p>}
      </Card>

      {mix.data && (
        <Card>
          <CardTitle aside={<span className="text-sm text-muted">{mix.data.songs.length} songs</span>}>
            Same kind of {mood}
          </CardTitle>
          {mix.data.songs.length === 0 ? (
            <p className="text-sm text-muted">No other songs carry this mood.</p>
          ) : (
            <table className="w-full text-sm">
              <tbody className="divide-y divide-line">
                {mix.data.songs.map((song, index) => (
                  <tr key={`${song.file_id ?? song.title}-${index}`}>
                    <td className="w-8 py-1.5 text-faint">{index + 1}</td>
                    <td className="py-1.5">
                      <span className="flex items-center gap-1">
                        {song.file_id && (
                          <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
                        )}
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
        </Card>
      )}
    </>
  );
}
