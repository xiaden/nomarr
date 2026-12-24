import { useState } from "react";

import { INDEXES_COPY, INDEXES_FOLD } from "@/copy/settings";
import { type IndexRow, type IndexTone, useIndexes } from "@/lib/indexes";
import { cn } from "@/lib/cn";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Control } from "@/ui/Control";
import { Input, Select } from "@/ui/Field";
import { Advanced } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";
import { Status } from "@/ui/Status";

const TONE_DOT: Record<IndexTone, string> = {
  current: "bg-calm",
  building: "bg-accent",
  missing: "bg-edge",
  error: "bg-alert",
};

function IndexRowView({ row }: { row: IndexRow }) {
  const label = row.label ?? (row.tone === "missing" ? "Build" : "Rebuild");
  const disabled = row.pending || row.tone === "building";
  return (
    <>
      <Control id={`index-${row.id.split("-")[0]}`} title={row.title} help={row.detail}>
        <span className="inline-flex items-center gap-1.5 text-sm text-muted">
          <span aria-hidden="true" className={cn("size-2 rounded-full", TONE_DOT[row.tone])} />
          {INDEXES_COPY.states[row.tone]}
        </span>
        {row.confirm ? (
          <ConfirmButton
            tone="quiet"
            size="md"
            title={row.confirm.title}
            body={row.confirm.body}
            confirmLabel={label}
            disabled={disabled}
            onConfirm={row.rebuild}
          >
            {label}
          </ConfirmButton>
        ) : (
          <Button disabled={disabled} onClick={row.rebuild}>
            {label}
          </Button>
        )}
      </Control>
      {row.progress && (
        <div className="pb-3">
          <ProgressBar {...row.progress} label={row.title} />
        </div>
      )}
      {row.error && <Status kind="error">{row.error.message}</Status>}
    </>
  );
}

/** Library map settings: the model it is built from, how it is laid out, and how far its edges are clipped. */
function MapLayout({ indexes }: { indexes: ReturnType<typeof useIndexes> }) {
  const status = indexes.map.data;
  const [backbone, setBackbone] = useState<string>();
  const [algorithm, setAlgorithm] = useState<string>();
  const [clip, setClip] = useState("");
  const copy = INDEXES_COPY.layout;
  if (!status) return null;
  // A stored map can come from a layout this version no longer has.
  const layouts = status.algorithms;
  const stored = status.algorithm && layouts.includes(status.algorithm) ? status.algorithm : status.default_algorithm;
  const clipValid = clip === "" || (Number(clip) >= 0 && Number(clip) <= 0.2);
  return (
    <Control id="map-layout" title={copy.title} help={copy.help}>
      <Select
        className="h-11 w-auto min-w-28"
        aria-label={INDEXES_COPY.map.model}
        value={backbone ?? status.backbone}
        onChange={(event) => setBackbone(event.target.value)}
      >
        {status.backbones.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </Select>
      {layouts.length > 1 && (
        <Select
          className="h-11 w-auto min-w-28"
          aria-label={INDEXES_COPY.map.layout}
          value={algorithm ?? stored}
          onChange={(event) => setAlgorithm(event.target.value)}
        >
          {layouts.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </Select>
      )}
      <Input
        aria-label={INDEXES_COPY.map.clip}
        placeholder={INDEXES_COPY.map.clip}
        title={INDEXES_COPY.map.clipHelp}
        inputMode="decimal"
        className="h-11 w-28"
        value={clip}
        onChange={(event) => setClip(event.target.value)}
      />
      <Button
        disabled={!clipValid || indexes.mapBuild.isPending || status.build.running}
        onClick={() =>
          indexes.mapBuild.mutate({
            backbone: backbone ?? status.backbone,
            algorithm: algorithm ?? stored,
            edge_clip: clip === "" ? null : Number(clip),
          })
        }
      >
        {copy.words[0]}
      </Button>
    </Control>
  );
}

/** One list of every search index, with its state and a Rebuild. */
export function IndexesSection() {
  const indexes = useIndexes(INDEXES_COPY.rows);
  const promote = indexes.promote;
  return (
    <Card>
      <CardTitle>Indexes</CardTitle>
      <p className="-mt-2 mb-2 text-sm text-muted">{INDEXES_COPY.intro}</p>
      {indexes.loading && indexes.rows.length === 0 && <Status kind="loading">Reading the indexes…</Status>}
      {indexes.rows.map((row) => (
        <IndexRowView key={row.id} row={row} />
      ))}
      <Advanced id={INDEXES_FOLD} title="More controls">
        {indexes.stats.map((row) => (
          <Control
            key={row.backbone_id}
            id="promote"
            title={`${INDEXES_COPY.promote.title}, ${row.backbone_id}`}
            help={row.hot_count > 0 ? INDEXES_COPY.promote.help : INDEXES_COPY.promote.nothing}
          >
            <ConfirmButton
              tone="quiet"
              size="md"
              title={`Promote ${row.backbone_id} vectors?`}
              body="Moves every newly made vector into the stored set and its index. Similar-song search keeps working throughout."
              confirmLabel="Move"
              disabled={promote.isPending || row.hot_count === 0}
              onConfirm={() => promote.mutate(row.backbone_id)}
            >
              Move {row.hot_count}
            </ConfirmButton>
          </Control>
        ))}
        {promote.error && <Status kind="error">{promote.error.message}</Status>}
        <MapLayout indexes={indexes} />
      </Advanced>
    </Card>
  );
}
