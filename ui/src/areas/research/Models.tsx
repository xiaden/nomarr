import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { MODELS_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { usePreferences } from "@/lib/preferences";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { Explain } from "@/ui/Layers";

type Model = components["schemas"]["MlModelResponse"];

function OutputLabel({ modelId, output }: { modelId: string; output: components["schemas"]["MlModelOutputResponse"] }) {
  const { mode } = usePreferences();
  const [value, setValue] = useState(output.label ?? "");
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PATCH("/api/web/machine-learning/model/{model_id}/output/{output_id}", {
          params: { path: { model_id: modelId, output_id: output.output_id } },
          body: { label: value.trim() },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research", "models"] }),
  });
  if (mode !== "expert") return <span>{output.label ?? <i className="text-muted">unlabelled</i>}</span>;
  return (
    <span className="flex gap-2">
      <Input
        className="h-8 max-w-56"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        aria-label={`Label for output ${output.output_index}`}
      />
      {value.trim() && value !== (output.label ?? "") && (
        <Button size="sm" disabled={save.isPending} onClick={() => save.mutate()}>
          Save
        </Button>
      )}
    </span>
  );
}

function ModelRow({ model }: { model: Model }) {
  const [open, setOpen] = useState(false);
  const { mode } = usePreferences();
  const queryClient = useQueryClient();
  const mark = useMutation({
    mutationFn: async (value: boolean) =>
      unwrap(
        await api.POST("/api/web/machine-learning/model/{model_id}/mark-configured", {
          params: { path: { model_id: model.id } },
          body: { value },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research", "models"] }),
  });
  const outputs = useQuery({
    queryKey: ["research", "models", model.id],
    enabled: open,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/machine-learning/model/{model_id}/output", {
          params: { path: { model_id: model.id } },
        }),
      ),
  });
  return (
    <li className="py-2">
      <button
        type="button"
        className="flex w-full items-baseline justify-between gap-3 text-left hover:text-accent"
        onClick={() => setOpen(!open)}
      >
        <span className="font-medium">{model.model_stem}</span>
        <span className="text-xs text-muted">
          {model.head_type} · {model.output_count} outputs · {model.fully_configured ? "configured" : "needs labels"}
        </span>
      </button>
      {open && (
        <ul className="mt-2 flex flex-col gap-1.5 pl-4 text-sm">
          {outputs.data?.map((output) => (
            <li key={output.output_id} className="flex items-center gap-3">
              <span className="w-6 text-right tabular-nums text-muted">{output.output_index ?? "?"}</span>
              <OutputLabel modelId={model.id} output={output} />
            </li>
          ))}
          {mode === "expert" && (
            <li className="pt-1">
              <Button
                size="sm"
                tone="ghost"
                disabled={mark.isPending}
                onClick={() => mark.mutate(!model.fully_configured)}
              >
                {model.fully_configured ? "Mark as needing labels" : "Mark as configured"}
              </Button>
            </li>
          )}
        </ul>
      )}
    </li>
  );
}

export function ModelsTab() {
  const models = useQuery({
    queryKey: ["research", "models"],
    queryFn: async () => unwrap(await api.GET("/api/web/machine-learning/model")),
  });
  const backbones = [...new Set((models.data ?? []).map((model) => model.backbone))].sort();
  return (
    <div className="flex flex-col gap-5">
      <Card>
        <Explain id="research.models" title="Backbones, heads and outputs">
          {MODELS_HOW}
        </Explain>
      </Card>
      {backbones.map((backbone) => (
        <Card key={backbone}>
          <CardTitle>{backbone}</CardTitle>
          <ul className="divide-y divide-line">
            {(models.data ?? [])
              .filter((model) => model.backbone === backbone)
              .sort((a, b) => a.model_stem.localeCompare(b.model_stem))
              .map((model) => (
                <ModelRow key={model.id} model={model} />
              ))}
          </ul>
        </Card>
      ))}
    </div>
  );
}
