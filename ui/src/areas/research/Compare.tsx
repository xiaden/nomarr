import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { COMPARE_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input, Label } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { ProgressBar } from "@/ui/Progress";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";

type State = components["schemas"]["CompareState"];
type Song = components["schemas"]["CompareSong"];
type Counts = components["schemas"]["CompareCounts"];

const KEY = ["research", "compare"];

export function SongRow({ song }: { song: Song }) {
  return (
    <li className="flex items-center gap-2 py-1">
      <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
      <span className="min-w-0 truncate text-sm">
        {song.title}
        {song.artist && <span className="text-muted"> — {song.artist}</span>}
      </span>
    </li>
  );
}

function IndexCard({ state }: { state: State }) {
  const queryClient = useQueryClient();
  const build = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/compare/index")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  const { backbones, build: progress } = state.index;
  return (
    <Card>
      <CardTitle>Section index</CardTitle>
      <ul className="divide-y divide-line text-sm">
        {backbones.map((b) => (
          <li key={b.backbone} className="flex flex-wrap justify-between gap-2 py-1.5">
            <span className="font-medium">{b.backbone}</span>
            <span className={b.ready ? "text-calm" : "text-accent"}>
              {b.ready
                ? `ready at ${b.threshold}${b.songs ? ` · ${formatCount(b.songs)} songs, ${formatCount(b.sections)} sections` : ""}`
                : `not built for threshold ${b.threshold}`}
            </span>
          </li>
        ))}
      </ul>
      {progress.running ? (
        <div className="mt-3 text-sm text-muted" role="status" aria-live="polite">
          Building {progress.backbone}… {formatCount(progress.done)} / {formatCount(progress.total)} songs
          <ProgressBar done={progress.done} total={progress.total} />
        </div>
      ) : backbones.some((b) => b.ready) ? (
        <Advanced id="research.compare.index" title="Rebuild the index">
          <p className="text-sm text-muted">
            Reads every song's stored sections again. Nomarr keeps the index current on its own; rebuild it after
            changing the threshold or the models.
          </p>
          <Button className="mt-3" size="sm" disabled={build.isPending} onClick={() => build.mutate()}>
            Rebuild the index
          </Button>
        </Advanced>
      ) : (
        <Button className="mt-3" size="sm" disabled={build.isPending} onClick={() => build.mutate()}>
          Build the index
        </Button>
      )}
      {build.isError && (
        <Status kind="error" className="mt-2">
          {build.error.message}
        </Status>
      )}
      {progress.error && (
        <Status kind="error" className="mt-2">
          Last build failed: {progress.error}
        </Status>
      )}
    </Card>
  );
}

function TrialCard() {
  const queryClient = useQueryClient();
  const trial = useQuery({
    queryKey: [...KEY, "trial"],
    queryFn: async () => unwrap(await api.GET("/api/web/research/compare/trial")),
    retry: false,
  });
  const vote = useMutation({
    mutationFn: async (choice: "a" | "b" | "same" | "skip") =>
      unwrap(
        await api.POST("/api/web/research/compare/trial/{trial_id}/vote", {
          params: { path: { trial_id: trial.data!.id } },
          body: { choice },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (trial.error) return <Status kind="error">{trial.error.message}</Status>;
  if (!trial.data) return <Status kind="loading">Building a pair…</Status>;
  const { seed, a, b } = trial.data;
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg bg-raised p-3">
        <p className="mb-1 text-xs uppercase tracking-wide text-muted">Seed</p>
        <ul>
          <SongRow song={seed} />
        </ul>
      </div>
      <div>
        <div className="grid grid-cols-[2.5rem_1fr_1fr] gap-x-3 border-b border-line pb-1 text-sm font-medium">
          <span className="text-right text-xs text-muted">#</span>
          <span>Playlist A</span>
          <span>Playlist B</span>
        </div>
        <ol className="divide-y divide-line">
          {a.map((songA, i) => (
            <li key={i} className="grid grid-cols-[2.5rem_1fr_1fr] items-center gap-x-3">
              <span className="text-right text-xs tabular-nums text-muted">{i + 1}</span>
              <ul className="min-w-0">
                <SongRow song={songA} />
              </ul>
              <ul className="min-w-0">{b[i] && <SongRow song={b[i]} />}</ul>
            </li>
          ))}
        </ol>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button tone="action" disabled={vote.isPending} onClick={() => vote.mutate("a")}>
          A fits better
        </Button>
        <Button tone="action" disabled={vote.isPending} onClick={() => vote.mutate("b")}>
          B fits better
        </Button>
        <Button disabled={vote.isPending} onClick={() => vote.mutate("same")}>
          About the same
        </Button>
        <Button tone="ghost" disabled={vote.isPending} onClick={() => vote.mutate("skip")}>
          Skip this pair
        </Button>
      </div>
      {vote.error && <Status kind="error">{vote.error.message}</Status>}
    </div>
  );
}

export function verdict(c: { sections: number; whole_song: number; p_value?: number | null }): string {
  const decided = c.sections + c.whole_song;
  if (decided === 0) return "No decided votes yet.";
  const leader = c.sections >= c.whole_song ? "Sections" : "The whole-song embedding";
  const odds =
    c.p_value === null || c.p_value === undefined
      ? ""
      : ` A split this uneven happens by chance ${Math.round(c.p_value * 100)}% of the time when neither is better.`;
  return `${leader} won ${Math.max(c.sections, c.whole_song)} of ${decided} decided votes.${odds}`;
}

export function CountsLine({ c }: { c: Counts }) {
  return (
    <span className="tabular-nums">
      sections {c.sections} · whole-song {c.whole_song} · same {c.same} · skipped {c.skipped}
    </span>
  );
}

function NewExperiment({ current }: { current: State["experiment"] }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    target_votes: current.target_votes,
    length: current.length,
  });
  const start = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/compare/experiment", { body: form })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  const field = (key: keyof typeof form, text: string, min: number, max: number) => (
    <Label text={text}>
      <Input
        type="number"
        min={min}
        max={max}
        className="h-8 w-24 tabular-nums"
        value={form[key]}
        onChange={(event) => setForm({ ...form, [key]: Number(event.target.value) })}
      />
    </Label>
  );
  return (
    <div className="flex flex-wrap items-end gap-3">
      {field("target_votes", "Votes before the result", 10, 200)}
      {field("length", "Songs per playlist", 5, 100)}
      <ConfirmButton
        tone="quiet"
        title="Start a new experiment?"
        body="The current experiment ends; its result (if it has votes) is kept in history."
        confirmLabel="Start"
        disabled={start.isPending}
        onConfirm={() => start.mutate()}
      >
        Start a new experiment
      </ConfirmButton>
      {start.error && (
        <Status kind="error" className="w-full">
          {start.error.message}
        </Status>
      )}
    </div>
  );
}

export function CompareTab() {
  const queryClient = useQueryClient();
  const state = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/research/compare")),
    refetchInterval: (query) => (query.state.data?.index.build.running ? 2000 : false),
  });
  const reveal = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/compare/reveal")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (!state.data)
    return state.isError ? (
      <Status kind="error">{state.error.message}</Status>
    ) : (
      <Status kind="loading">Loading…</Status>
    );
  const { experiment, result, history } = state.data;
  const anyReady = state.data.index.backbones.some((b) => b.ready);
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardTitle
          aside={
            <span className="text-sm tabular-nums text-muted">
              {experiment.votes} / {experiment.target_votes} votes
            </span>
          }
        >
          Playlists with and without sections
        </CardTitle>
        <Explain id="research.compare" title="How the comparison works">
          {COMPARE_HOW}
        </Explain>
        <div className="my-3">
          <ProgressBar done={experiment.votes} total={experiment.target_votes} />
        </div>
        {experiment.finished && result ? (
          <div className="flex flex-col gap-2 text-sm">
            <p className="font-medium">{verdict(result.overall)}</p>
            <CountsLine c={result.overall} />
            {Object.entries(result.per_backbone).map(([backbone, c]) => (
              <p key={backbone} className="text-muted">
                {backbone}: <CountsLine c={c} />
              </p>
            ))}
          </div>
        ) : anyReady ? (
          <TrialCard />
        ) : (
          <p className="text-sm text-muted">Build the section index below to start comparing.</p>
        )}
        {!experiment.finished && experiment.votes > 0 && (
          <div className="mt-4">
            <ConfirmButton
              tone="quiet"
              title="Reveal the result now?"
              body={`You have ${experiment.votes} of ${experiment.target_votes} votes. Revealing ends this experiment; start a new one to keep going.`}
              confirmLabel="Reveal and end"
              disabled={reveal.isPending}
              onConfirm={() => reveal.mutate()}
            >
              Reveal now
            </ConfirmButton>
            {reveal.isError && (
              <Status kind="error" className="mt-2">
                {reveal.error.message}
              </Status>
            )}
          </div>
        )}
        <Advanced id="research.compare.setup" title="New experiment">
          <NewExperiment key={experiment.id} current={experiment} />
        </Advanced>
      </Card>
      <IndexCard state={state.data} />
      {history.length > 0 && (
        <Card>
          <CardTitle>Earlier experiments</CardTitle>
          <ul className="divide-y divide-line text-sm">
            {history.map((h) => (
              <li key={h.id} className="py-2">
                <p>{verdict(h.result.overall)}</p>
                <p className="text-xs text-muted">
                  {new Date(h.ended_at_ms).toLocaleDateString()} · {h.length} songs
                  {h.artist_cap != null && `, at most ${h.artist_cap} per artist`}
                  {h.revealed_early && " · revealed early"}
                </p>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
