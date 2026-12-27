import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useState } from "react";

import { THRESHOLDS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import { withoutSaved } from "@/lib/drafts";
import type { components } from "@/lib/api-schema";
import { cutoffText } from "@/lib/format";
import { Button } from "@/ui/Button";
import { ConfirmButton } from "@/ui/Confirm";
import { Input } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

type Values = components["schemas"]["TierCutoffValues"];
type Output = components["schemas"]["LabelCutoffsItem"];
type Key = keyof Values;

const CUTOFFS: { key: Key; label: string }[] = [
  { key: "loose", label: "Loose from" },
  { key: "regular", label: "Regular from" },
  { key: "strict", label: "Strict from" },
];

/** Plain-language check matching the server's rules, so mistakes show before saving. */
function problem(v: Values): string | null {
  if (Object.values(v).some((n) => !(n > 0 && n <= 1))) return "Every value must be above 0 and at most 1.";
  if (!(v.loose <= v.regular && v.regular <= v.strict)) return "Cut-offs must rise: loose ≤ regular ≤ strict.";
  return null;
}

function shippedText(v: Values): string {
  return `loose ${cutoffText(v.loose)} · regular ${cutoffText(v.regular)} · strict ${cutoffText(v.strict)}`;
}

function LabelEditor({ output }: { output: Output }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const values = Object.fromEntries(
    CUTOFFS.map(({ key }) => [key, Number(draft[key] ?? output.cutoffs[key])]),
  ) as Values;
  const issue = problem(values);
  const path = { head_name: output.head, output_index: output.output_index };
  // `sent` is what was typed when the request left; anything typed since is still unsaved.
  const done = async (sent: Record<string, string>) => {
    await queryClient.invalidateQueries({ queryKey: ["research"] });
    setDraft((current) => Object.entries(sent).reduce((left, [key, value]) => withoutSaved(left, key, value), current));
  };
  const save = useMutation<unknown, Error, Record<string, string>>({
    mutationFn: async () =>
      unwrap(
        await api.PUT("/api/web/calibration/thresholds/{head_name}/{output_index}", { params: { path }, body: values }),
      ),
    onSuccess: (_data, sent) => done(sent),
  });
  const reset = useMutation<unknown, Error, Record<string, string>>({
    mutationFn: async () =>
      unwrap(await api.DELETE("/api/web/calibration/thresholds/{head_name}/{output_index}", { params: { path } })),
    onSuccess: (_data, sent) => done(sent),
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
        value={draft[key] ?? String(output.cutoffs[key])}
        onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
      />
    </label>
  );
  const error = save.error ?? reset.error;
  return (
    <div className="mt-3 rounded-lg bg-raised p-3">
      <div className="flex max-w-xs flex-col gap-2">{CUTOFFS.map(field)}</div>
      <p className="mt-3 text-xs tabular-nums text-muted">Shipped: {shippedText(output.shipped)}</p>
      {issue && Object.keys(draft).length > 0 && (
        <Status kind="error" className="mt-2">
          {issue}
        </Status>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <ConfirmButton
          tone="quiet"
          title={`Save cut-offs for ${output.label}?`}
          body="Every song's moods are re-decided from the stored analysis, and files are rewritten if this library writes tags automatically."
          confirmLabel="Save and re-apply"
          disabled={Object.keys(draft).length === 0 || !!issue || save.isPending}
          onConfirm={() => save.mutate(draft)}
        >
          Save and re-apply
        </ConfirmButton>
        {Object.keys(draft).length > 0 && (
          <Button size="sm" tone="ghost" onClick={() => setDraft({})}>
            Discard
          </Button>
        )}
        {!output.is_default && (
          <ConfirmButton
            tone="quiet"
            title={`Reset ${output.label} to the shipped cut-offs?`}
            body={`${shippedText(output.shipped)}; every song is then re-decided.`}
            confirmLabel="Reset and re-apply"
            disabled={reset.isPending}
            onConfirm={() => reset.mutate(draft)}
          >
            <RotateCcw className="size-4" /> Reset to shipped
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
  const heads = [...new Set(list.data.outputs.map((output) => output.head))];
  return (
    <div>
      <Explain id="research.thresholds" title="How tiers are decided">
        {THRESHOLDS_HOW}
      </Explain>
      <ul className="mt-2 divide-y divide-line">
        {heads.map((head) => (
          <li key={head} className="py-2">
            <p className="text-xs text-muted">{head}</p>
            <ul>
              {list.data.outputs
                .filter((output) => output.head === head)
                .map((output) => {
                  const id = `${output.head}:${output.output_index}`;
                  return (
                    <li key={id}>
                      <button
                        type="button"
                        className="flex min-h-11 w-full flex-wrap items-center justify-between gap-x-2 text-left hover:text-accent"
                        onClick={() => setOpen(open === id ? null : id)}
                      >
                        <span>{output.label}</span>
                        <span className="text-xs tabular-nums text-muted">
                          {output.is_default ? "shipped" : <span className="text-accent">custom</span>} ·{" "}
                          {shippedText(output.cutoffs)}
                        </span>
                      </button>
                      {open === id && <LabelEditor output={output} />}
                    </li>
                  );
                })}
            </ul>
          </li>
        ))}
      </ul>
    </div>
  );
}
