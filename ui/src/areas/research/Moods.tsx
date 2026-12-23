import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { MOODS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input, Label } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";

import { SongRow, verdict } from "./Compare";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";

type State = components["schemas"]["MoodState"];
type Result = components["schemas"]["MoodResult"];
type Counts = components["schemas"]["MoodCounts"];
type Answer = "a" | "b" | "both" | "neither";

const KEY = ["research", "moods"];

const KIND_LABELS: Record<string, string> = {
  unseeded: "Mood alone",
  seeded: "Mood from a seed",
};
const MODE_LABELS: Record<string, string> = {
  top: "Top picks",
  outlier: "Outliers",
};

function question(kind: string, mood: string): string {
  return kind === "seeded"
    ? `Which fits a ${mood} playlist built from this seed?`
    : `Which fits a ${mood} playlist better?`;
}

function CountsLine({ c }: { c: Counts }) {
  return (
    <span className="tabular-nums">
      sections {c.sections} · whole-song {c.whole_song} · both fit {c.both_fit} · neither fits {c.neither_fits} ·
      skipped {c.skipped}
    </span>
  );
}

function Split({
  title,
  rows,
  labels,
}: {
  title: string;
  rows: Record<string, Counts>;
  labels?: Record<string, string>;
}) {
  const entries = Object.entries(rows);
  if (entries.length === 0) return null;
  return (
    <div>
      <p className="text-muted">{title}</p>
      {entries.map(([name, c]) => (
        <p key={name} className="text-muted">
          {labels?.[name] ?? name}: {verdict(c)} <CountsLine c={c} />
        </p>
      ))}
    </div>
  );
}

function ResultBlock({ result }: { result: Result }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p className="font-medium">{verdict(result.overall)}</p>
      <CountsLine c={result.overall} />
      <Split title="By kind of duel" rows={result.per_kind} labels={KIND_LABELS} />
      <Split title="By mood" rows={result.per_mood} />
      <Split title="By kind of pick" rows={result.per_mode} labels={MODE_LABELS} />
    </div>
  );
}

function DuelCard() {
  const queryClient = useQueryClient();
  const duel = useQuery({
    queryKey: [...KEY, "duel"],
    queryFn: async () => unwrap(await api.GET("/api/web/research/moods/duel")),
    retry: false,
  });
  const [answer, setAnswer] = useState<Answer | null>(null);
  const vote = useMutation({
    mutationFn: async (skip: boolean) =>
      unwrap(
        await api.POST("/api/web/research/moods/duel/{duel_id}/vote", {
          params: { path: { duel_id: duel.data!.id } },
          body: skip ? { skip: true } : { answer, skip: false },
        }),
      ),
    onSuccess: () => {
      setAnswer(null);
      void queryClient.invalidateQueries({ queryKey: KEY });
    },
  });
  if (duel.error) return <Status kind="error">{duel.error.message}</Status>;
  if (!duel.data) return <Status kind="loading">Finding a disagreement…</Status>;
  const { kind, mood, seed, a, b } = duel.data;
  const option = (value: Answer, label: string) => (
    <Button
      size="sm"
      tone={answer === value ? "action" : "quiet"}
      aria-pressed={answer === value}
      onClick={() => setAnswer(value)}
    >
      {label}
    </Button>
  );
  return (
    <div className="flex flex-col gap-4">
      <p className="text-base font-medium">{question(kind, mood)}</p>
      {seed && (
        <div className="rounded-lg bg-raised p-3">
          <p className="mb-1 text-xs uppercase tracking-wide text-muted">Seed</p>
          <ul>
            <SongRow song={seed} />
          </ul>
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {(
          [
            ["A", a],
            ["B", b],
          ] as const
        ).map(([label, song]) => (
          <div key={label} className="rounded-lg bg-raised p-3">
            <p className="mb-1 text-sm font-medium">{label}</p>
            <ul>
              <SongRow song={song} />
            </ul>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {option("a", "A")}
        {option("b", "B")}
        {option("both", "Both fit")}
        {option("neither", "Neither fits")}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button tone="primary" disabled={answer === null || vote.isPending} onClick={() => vote.mutate(false)}>
          Next duel
        </Button>
        <Button tone="ghost" disabled={vote.isPending} onClick={() => vote.mutate(true)}>
          Skip this duel
        </Button>
      </div>
      {vote.error && <Status kind="error">{vote.error.message}</Status>}
    </div>
  );
}

function IndexCard({ index }: { index: State["index"] }) {
  const queryClient = useQueryClient();
  const build = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/moods/index")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  const progress = index.build;
  return (
    <Card>
      <CardTitle>Mood index</CardTitle>
      <p className="text-sm text-muted">
        {index.ready
          ? `Ready${index.songs ? ` · ${formatCount(index.songs)} songs` : ""} (musicnn sections at ${index.threshold})`
          : "Not built yet. It reads each song's stored mood streams; nothing is re-analysed."}
      </p>
      {progress.running ? (
        <div className="mt-3 text-sm text-muted" role="status" aria-live="polite">
          Building {progress.backbone}… {formatCount(progress.done)} / {formatCount(progress.total)} songs
          <ProgressBar done={progress.done} total={progress.total} />
        </div>
      ) : index.ready ? (
        <Advanced id="research.moods.index" title="Rebuild the mood index">
          <p className="text-sm text-muted">
            Reads each song's stored mood streams again; nothing is re-analysed. Nomarr keeps the index current on its
            own.
          </p>
          <Button className="mt-3" size="sm" disabled={build.isPending} onClick={() => build.mutate()}>
            Rebuild the mood index
          </Button>
        </Advanced>
      ) : (
        <Button className="mt-3" size="sm" disabled={build.isPending} onClick={() => build.mutate()}>
          Build the mood index
        </Button>
      )}
      {progress.error && (
        <Status kind="error" className="mt-2">
          Last build failed: {progress.error}
        </Status>
      )}
    </Card>
  );
}

function NewExperiment({ current }: { current: State["experiment"] }) {
  const queryClient = useQueryClient();
  const [target, setTarget] = useState(current.target_votes);
  const start = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/research/moods/experiment", {
          body: { target_votes: target },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Label text="Duels before the result">
        <Input
          type="number"
          min={20}
          max={500}
          className="h-8 w-24 tabular-nums"
          value={target}
          onChange={(event) => setTarget(Number(event.target.value))}
        />
      </Label>
      <ConfirmButton
        tone="quiet"
        title="Start a new experiment?"
        body="The current experiment ends; its result (if it has answered duels) is kept in history."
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

export function MoodsTab() {
  const queryClient = useQueryClient();
  const state = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/research/moods")),
    refetchInterval: (query) => (query.state.data?.index.build.running ? 2000 : false),
  });
  const reveal = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/research/moods/reveal")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (!state.data)
    return state.isError ? (
      <Status kind="error">{state.error.message}</Status>
    ) : (
      <Status kind="loading">Loading…</Status>
    );
  const { experiment, result, history, index } = state.data;
  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardTitle
          aside={
            <span className="text-sm tabular-nums text-muted">
              {experiment.votes} / {experiment.target_votes} duels
            </span>
          }
        >
          Moods: by section or over the whole song
        </CardTitle>
        <Explain id="research.moods" title="How the mood duels work">
          {MOODS_HOW}
        </Explain>
        <div className="my-3">
          <ProgressBar done={experiment.votes} total={experiment.target_votes} />
        </div>
        {experiment.finished && result ? (
          <ResultBlock result={result} />
        ) : index.ready ? (
          <DuelCard />
        ) : (
          <p className="text-sm text-muted">Build the mood index below to start.</p>
        )}
        {!experiment.finished && experiment.votes > 0 && (
          <div className="mt-4">
            <ConfirmButton
              tone="quiet"
              title="Reveal the result now?"
              body={`You have answered ${experiment.votes} of ${experiment.target_votes} duels. Revealing ends this experiment; start a new one to keep going.`}
              confirmLabel="Reveal and end"
              disabled={reveal.isPending}
              onConfirm={() => reveal.mutate()}
            >
              Reveal now
            </ConfirmButton>
          </div>
        )}
        <Advanced id="research.moods.setup" title="New experiment">
          <NewExperiment key={experiment.id} current={experiment} />
        </Advanced>
      </Card>
      <IndexCard index={index} />
      {history.length > 0 && (
        <Card>
          <CardTitle>Earlier experiments</CardTitle>
          <ul className="divide-y divide-line text-sm">
            {history.map((h) => (
              <li key={h.id} className="py-2">
                <p>{verdict(h.result.overall)}</p>
                <p className="text-xs text-muted">
                  {new Date(h.ended_at_ms).toLocaleDateString()}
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
