import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useState } from "react";

import { THRESHOLDS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { ConfirmButton } from "@/ui/Confirm";
import { Input } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

type Values = components["schemas"]["HeadThresholdValues"];
type Head = components["schemas"]["HeadThresholdsItem"];
type Key = keyof Values;

const CUTOFFS: { key: Key; label: string }[] = [
  { key: "loose", label: "Loose from" },
  { key: "regular", label: "Regular from" },
  { key: "strict", label: "Strict from" },
];
const CAPS: { key: Key; label: string }[] = [
  { key: "max_std_strict", label: "Strict needs variation below" },
  { key: "max_std_regular", label: "Regular needs variation below" },
  { key: "max_std_any", label: "Any tier needs variation below" },
];

/** Plain-language check matching the server's rules, so mistakes show before saving. */
function problem(v: Values): string | null {
  if (Object.values(v).some((n) => !(n > 0 && n <= 1))) return "Every value must be above 0 and at most 1.";
  if (!(v.loose <= v.regular && v.regular <= v.strict)) return "Cut-offs must rise: loose ≤ regular ≤ strict.";
  if (!(v.max_std_strict <= v.max_std_regular && v.max_std_regular <= v.max_std_any))
    return "Variation caps must rise: strict ≤ regular ≤ any tier.";
  return null;
}

function HeadEditor({ head, defaults }: { head: Head; defaults: Values }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const values = Object.fromEntries(
    (Object.keys(head.thresholds) as Key[]).map((key) => [key, Number(draft[key] ?? head.thresholds[key])]),
  ) as Values;
  const issue = problem(values);
  const done = () => {
    setDraft({});
    void queryClient.invalidateQueries({ queryKey: ["research"] });
  };
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PUT("/api/web/calibration/thresholds/{head_name}", {
          params: { path: { head_name: head.head } },
          body: values,
        }),
      ),
    onSuccess: done,
  });
  const reset = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.DELETE("/api/web/calibration/thresholds/{head_name}", { params: { path: { head_name: head.head } } }),
      ),
    onSuccess: done,
  });
  const field = ({ key, label }: { key: Key; label: string }) => (
    <label key={key} className="flex items-center justify-between gap-3 text-sm">
      <span className="text-muted">{label}</span>
      <Input
        type="number"
        step="0.01"
        min="0.01"
        max="1"
        className="h-8 w-24 tabular-nums"
        value={draft[key] ?? String(head.thresholds[key])}
        onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
      />
    </label>
  );
  const error = save.error ?? reset.error;
  return (
    <div className="mt-3 rounded-lg bg-raised p-3">
      <p className="mb-3 text-xs text-muted">Labels: {head.labels.join(" / ")}</p>
      <div className="grid gap-x-8 gap-y-2 sm:grid-cols-2">
        <div className="flex flex-col gap-2">{CUTOFFS.map(field)}</div>
        <div className="flex flex-col gap-2">{CAPS.map(field)}</div>
      </div>
      {issue && Object.keys(draft).length > 0 && (
        <Status kind="error" className="mt-2">
          {issue}
        </Status>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <ConfirmButton
          tone="quiet"
          title={`Save thresholds for ${head.head}?`}
          body="Every song's moods are re-decided from the stored analysis, and files are rewritten if this library writes tags automatically."
          confirmLabel="Save and re-apply"
          disabled={Object.keys(draft).length === 0 || !!issue || save.isPending}
          onConfirm={() => save.mutate()}
        >
          Save and re-apply
        </ConfirmButton>
        {Object.keys(draft).length > 0 && (
          <Button size="sm" tone="ghost" onClick={() => setDraft({})}>
            Discard
          </Button>
        )}
        {!head.is_default && (
          <ConfirmButton
            tone="quiet"
            title={`Reset ${head.head} to the defaults?`}
            body={`Loose ${defaults.loose}, regular ${defaults.regular}, strict ${defaults.strict}; every song is then re-decided.`}
            confirmLabel="Reset and re-apply"
            disabled={reset.isPending}
            onConfirm={() => reset.mutate()}
          >
            <RotateCcw className="size-4" /> Reset to defaults
          </ConfirmButton>
        )}
      </div>
      {error && (
        <Status kind="error" className="mt-2">
          {error.message}
        </Status>
      )}
    </div>
  );
}

export function HeadThresholds() {
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["research", "thresholds"],
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/thresholds")),
  });
  if (!list.data)
    return list.isError ? <Status kind="error">{list.error.message}</Status> : <Status kind="loading">Loading…</Status>;
  return (
    <div>
      <Explain id="research.thresholds" title="How tiers are decided">
        {THRESHOLDS_HOW}
      </Explain>
      <ul className="mt-2 divide-y divide-line">
        {list.data.heads.map((head) => (
          <li key={head.head} className="py-2">
            <button
              type="button"
              className="flex w-full flex-wrap items-baseline justify-between gap-2 text-left hover:text-accent"
              onClick={() => setOpen(open === head.head ? null : head.head)}
            >
              <span className="font-medium">{head.head}</span>
              <span className="text-xs tabular-nums text-muted">
                {head.is_default ? "defaults" : <span className="text-accent">custom</span>} · loose{" "}
                {head.thresholds.loose} · regular {head.thresholds.regular} · strict {head.thresholds.strict}
              </span>
            </button>
            {open === head.head && (
              <HeadEditor key={JSON.stringify(head.thresholds)} head={head} defaults={list.data.defaults} />
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
