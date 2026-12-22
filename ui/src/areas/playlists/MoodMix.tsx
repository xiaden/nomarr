import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";

import { MOOD_MIX_HOW, MOOD_MIX_INTRO } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";
import { SearchField } from "@/ui/SearchField";
import { IndexState } from "@/ui/IndexState";

type Mood = components["schemas"]["MoodMixStatus"]["moods"][number];

/**
 * The mood mix index. Simple shows it only when something needs saying (building, failed, not built; a missing
 * index builds by itself). Rebuilding is a power tool, so it lives behind Advanced.
 */
function MixIndex({ status }: { status: components["schemas"]["MoodMixStatus"] | undefined }) {
  const queryClient = useQueryClient();
  const rebuild = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/mood-mix/rebuild")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["mood-mix", "status"] }),
  });
  const quiet = status?.ready && !status.building && !status.error;
  return (
    <>
      {!quiet && (
        <div className="mt-3">
          <IndexState name="mood mix index" status={status} />
        </div>
      )}
      <Advanced id="playlists.mood-mix-index" title="Mood mix index">
        <IndexState
          name="mood mix index"
          status={status}
          onBuild={() => rebuild.mutate()}
          pending={rebuild.isPending}
        />
        {rebuild.isError && (
          <Status kind="error" className="mt-2">
            {rebuild.error.message}
          </Status>
        )}
      </Advanced>
    </>
  );
}

export function MoodMix() {
  const status = useQuery({
    queryKey: ["mood-mix", "status"],
    queryFn: async () => unwrap(await api.GET("/api/web/mood-mix/status")),
    // A missing index starts building by itself, so keep asking until it is ready.
    refetchInterval: (query) => (query.state.data?.building || query.state.data?.ready === false ? 2000 : false),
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
        <SearchField
          label="Find a seed song"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Find a seed song…"
        />
        {deferred && (
          <ul className="mt-3 max-h-64 overflow-y-auto text-sm">
            {songs.data?.files.map((song) => {
              const label = `${songLabel(song)} · ${song.artist ?? ""}`;
              return (
                <li key={song.file_id} className="flex items-center gap-1">
                  <PlayButton song={toPlayable(song)} />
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
        <p className="mt-4 break-words text-sm">
          {seed ? <>Seed: {seed.label}</> : <span className="text-muted">No seed song picked yet. Search above.</span>}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Select
            className="w-40"
            value={mood}
            onChange={(event) => setMood(event.target.value as Mood)}
            aria-label="Mood"
          >
            {(status.data?.moods ?? ["happy"]).map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </Select>
          <Button
            tone="primary"
            className="shrink-0 whitespace-nowrap"
            disabled={!seed || status.data?.ready === false || mix.isPending}
            onClick={() => mix.mutate()}
          >
            {mix.isPending ? "Mixing…" : "Make mix"}
          </Button>
        </div>
        <MixIndex status={status.data} />
        <Explain id="playlists.mood-mix" title="How does it work?">
          {MOOD_MIX_HOW}
        </Explain>
        {mix.isError && (
          <Status kind="error" className="mt-2">
            {mix.error.message}
          </Status>
        )}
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
                    <td className="w-8 py-1.5 text-muted">{index + 1}</td>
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
