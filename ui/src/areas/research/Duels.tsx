import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { DUELS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input, Label } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";

import { SongRow, verdict } from "./Compare";

type State = components["schemas"]["DuelState"];
type Result = components["schemas"]["DuelResult"];
type DuelCounts = components["schemas"]["DuelCounts"];
type Answer = "a" | "b" | "both" | "neither";

const MODES: Record<string, string> = {
  top: "Top picks (each method's best song the other leaves out)",
  outlier: "Outliers (the songs they disagree on most)",
};

function CountsLine({ c }: { c: DuelCounts }) {
  return (
    <span className="tabular-nums">
      sections {c.sections} · whole-song {c.whole_song} · both fit{" "}
      {c.both_fit ?? 0} · neither fits {c.neither_fits ?? 0}
      {(c.same ?? 0) > 0 && ` · same ${c.same}`} · skipped {c.skipped}
    </span>
  );
}

const KEY = ["research", "duels"];

const QUESTIONS: { key: "closer" | "next"; text: string }[] = [
  { key: "closer", text: "Which sounds closer to the seed?" },
  { key: "next", text: "Which would you rather hear next?" },
];

function AnswerRow({
  text,
  value,
  onChange,
}: {
  text: string;
  value: Answer | null;
  onChange: (answer: Answer) => void;
}) {
  const option = (answer: Answer, label: string) => (
    <Button
      size="sm"
      tone={value === answer ? "primary" : "quiet"}
      aria-pressed={value === answer}
      onClick={() => onChange(answer)}
    >
      {label}
    </Button>
  );
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="w-full text-sm sm:w-64">{text}</span>
      {option("a", "A")}
      {option("b", "B")}
      {option("both", "Both fit")}
      {option("neither", "Neither fits")}
    </div>
  );
}

function DuelCard() {
  const queryClient = useQueryClient();
  const duel = useQuery({
    queryKey: [...KEY, "duel"],
    queryFn: async () => unwrap(await api.GET("/api/web/research/duels/duel")),
    retry: false,
  });
  const [answers, setAnswers] = useState<{
    closer: Answer | null;
    next: Answer | null;
  }>({ closer: null, next: null });
  const vote = useMutation({
    mutationFn: async (skip: boolean) =>
      unwrap(
        await api.POST("/api/web/research/duels/duel/{duel_id}/vote", {
          params: { path: { duel_id: duel.data!.id } },
          body: skip ? { skip: true } : { ...answers, skip: false },
        }),
      ),
    onSuccess: () => {
      setAnswers({ closer: null, next: null });
      void queryClient.invalidateQueries({ queryKey: KEY });
    },
  });
  if (duel.error)
    return <p className="text-sm text-muted">{duel.error.message}</p>;
  if (!duel.data)
    return <p className="text-sm text-muted">Finding a disagreement…</p>;
  const { seed, a, b } = duel.data;
  const ready = answers.closer !== null && answers.next !== null;
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-lg bg-raised/50 p-3">
        <p className="mb-1 text-xs uppercase tracking-wide text-faint">Seed</p>
        <ul>
          <SongRow song={seed} />
        </ul>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          ["A", a],
          ["B", b],
        ].map(([label, song]) => (
          <div
            key={label as string}
            className="rounded-lg border border-line p-3"
          >
            <p className="mb-1 text-sm font-medium">{label as string}</p>
            <ul>
              <SongRow song={song as typeof a} />
            </ul>
          </div>
        ))}
      </div>
      <div className="flex flex-col gap-2">
        {QUESTIONS.map((q) => (
          <AnswerRow
            key={q.key}
            text={q.text}
            value={answers[q.key]}
            onChange={(answer) => setAnswers({ ...answers, [q.key]: answer })}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          tone="primary"
          disabled={!ready || vote.isPending}
          onClick={() => vote.mutate(false)}
        >
          Next duel
        </Button>
        <Button
          tone="ghost"
          disabled={vote.isPending}
          onClick={() => vote.mutate(true)}
        >
          Skip this duel
        </Button>
      </div>
      {vote.error && <p className="text-sm text-alert">{vote.error.message}</p>}
    </div>
  );
}

function ResultBlock({ result }: { result: Result }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      {QUESTIONS.map((q) => (
        <div key={q.key}>
          <p className="text-faint">{q.text}</p>
          <p className="font-medium">{verdict(result[q.key].overall)}</p>
          <CountsLine c={result[q.key].overall} />
          {Object.entries(result[q.key].per_mode ?? {}).map(([mode, c]) => (
            <p key={mode} className="text-muted">
              {MODES[mode] ?? mode}: {verdict(c)} <CountsLine c={c} />
            </p>
          ))}
          {Object.entries(result[q.key].per_backbone).map(([backbone, c]) => (
            <p key={backbone} className="text-muted">
              {backbone}: <CountsLine c={c} />
            </p>
          ))}
        </div>
      ))}
    </div>
  );
}

function NewExperiment({ current }: { current: State["experiment"] }) {
  const queryClient = useQueryClient();
  const [target, setTarget] = useState(current.target_votes);
  const start = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/research/duels/experiment", {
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
        <p className="w-full text-sm text-alert">{start.error.message}</p>
      )}
    </div>
  );
}

export function DuelsTab() {
  const queryClient = useQueryClient();
  const state = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/research/duels")),
  });
  const reveal = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/web/research/duels/reveal")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: KEY }),
  });
  if (!state.data) return null;
  const { experiment, result, history } = state.data;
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
          Head to head: where the methods disagree
        </CardTitle>
        <Explain id="research.duels" title="How the duels work">
          {DUELS_HOW}
        </Explain>
        <div className="my-3">
          <ProgressBar
            done={experiment.votes}
            total={experiment.target_votes}
          />
        </div>
        {experiment.finished && result ? (
          <ResultBlock result={result} />
        ) : (
          <DuelCard />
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
        <Advanced id="research.duels.setup" title="New experiment">
          <NewExperiment key={experiment.id} current={experiment} />
        </Advanced>
      </Card>
      {history.length > 0 && (
        <Card>
          <CardTitle>Earlier experiments</CardTitle>
          <ul className="divide-y divide-line text-sm">
            {history.map((h) => (
              <li key={h.id} className="py-2">
                <p>Closer: {verdict(h.result.closer.overall)}</p>
                <p>Rather hear next: {verdict(h.result.next.overall)}</p>
                <p className="text-xs text-faint">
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
