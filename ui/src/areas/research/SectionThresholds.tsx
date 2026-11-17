import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import { useState } from "react";

import { SECTIONS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { Input } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";

type Row = components["schemas"]["SectionThresholdItem"];

function BackboneRow({
  row,
  minimum,
  maximum,
}: {
  row: Row;
  minimum: number;
  maximum: number;
}) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<string | null>(null);
  const value = Number(draft ?? row.threshold);
  const issue =
    draft !== null && !(value >= minimum && value <= maximum)
      ? `Use a value from ${minimum} to ${maximum}.`
      : null;
  const done = () => {
    setDraft(null);
    void queryClient.invalidateQueries({ queryKey: ["research", "sections"] });
  };
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PUT(
          "/api/web/machine-learning/section-thresholds/{backbone}",
          {
            params: { path: { backbone: row.backbone } },
            body: { threshold: value },
          },
        ),
      ),
    onSuccess: done,
  });
  const reset = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.DELETE(
          "/api/web/machine-learning/section-thresholds/{backbone}",
          {
            params: { path: { backbone: row.backbone } },
          },
        ),
      ),
    onSuccess: done,
  });
  const error = save.error ?? reset.error;
  return (
    <li className="flex flex-col gap-1 py-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="w-24 font-medium">{row.backbone}</span>
        <Input
          type="number"
          step="0.05"
          min={minimum}
          max={maximum}
          aria-label={`${row.backbone} section threshold`}
          className="h-8 w-24 tabular-nums"
          value={draft ?? String(row.threshold)}
          onChange={(event) => setDraft(event.target.value)}
        />
        <span className="text-xs text-faint">
          {row.is_default ? (
            "measured default"
          ) : (
            <span className="text-accent">custom · default {row.default}</span>
          )}
        </span>
        {draft !== null && (
          <>
            <Button
              size="sm"
              disabled={!!issue || save.isPending}
              onClick={() => save.mutate()}
            >
              Save
            </Button>
            <Button size="sm" tone="ghost" onClick={() => setDraft(null)}>
              Discard
            </Button>
          </>
        )}
        {!row.is_default && draft === null && (
          <Button
            size="sm"
            tone="ghost"
            disabled={reset.isPending}
            onClick={() => reset.mutate()}
          >
            <RotateCcw className="size-4" /> Reset to {row.default}
          </Button>
        )}
      </div>
      {issue && <p className="text-sm text-alert">{issue}</p>}
      {error && <p className="text-sm text-alert">{error.message}</p>}
    </li>
  );
}

export function SectionThresholds() {
  const list = useQuery({
    queryKey: ["research", "sections"],
    queryFn: async () =>
      unwrap(await api.GET("/api/web/machine-learning/section-thresholds")),
  });
  return (
    <>
      <Explain id="research.sections" title="How songs are cut into sections">
        {SECTIONS_HOW}
      </Explain>
      <Advanced
        id="research.sections.edit"
        title="Section threshold per backbone"
      >
        {list.data && (
          <ul className="divide-y divide-line">
            {list.data.backbones.map((row) => (
              <BackboneRow
                key={`${row.backbone}-${row.threshold}`}
                row={row}
                minimum={list.data.minimum}
                maximum={list.data.maximum}
              />
            ))}
          </ul>
        )}
      </Advanced>
    </>
  );
}
