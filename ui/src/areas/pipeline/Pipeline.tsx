import { Check, CircleStop, Plus, RefreshCw, Trash2, Wrench } from "lucide-react";
import { useEffect, useState } from "react";

import { AreaPage } from "@/areas/AreaPage";
import {
  FULL_WRITE_PENDING,
  STAGE_EXPLAINERS,
  WATCH_EXPLAINER,
  WATCH_LABELS,
  WRITE_MODE_HINTS,
  WRITE_MODE_LABELS,
} from "@/copy/pipeline";
import {
  type Library,
  type LibraryChanges,
  useLibraries,
  useLibraryActions,
  type WriteAuthority,
} from "@/lib/libraries";
import { describeLibrary, STAGES, type StageKey } from "@/lib/stage";
import { useStatus } from "@/lib/status";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Advanced } from "@/ui/Layers";

import { LibraryNow } from "./LibraryNow";
import { Setup } from "./Setup";
import { Steps } from "./Steps";
import { WriteModeConfirm } from "./WriteModeConfirm";
import { Status } from "@/ui/Status";
import { Segmented } from "@/ui/Segmented";
import { Checkbox } from "@/ui/Checkbox";
import { Input } from "@/ui/Field";
import { Sheet } from "@/ui/Sheet";

const AUTHORITY: { value: WriteAuthority; label: string; hint: string }[] = [
  { value: "none", label: "Normal", hint: "Write pending tags; skip files changed outside Nomarr." },
  {
    value: "files",
    label: "Trust Nomarr",
    hint: "Write Nomarr's tags over files that changed elsewhere but hold the same audio.",
  },
  {
    value: "database",
    label: "Trust files",
    hint: "Take the tags of same-audio files that changed elsewhere. Edits to those songs not yet written are lost.",
  },
];

const WRITE_OPTIONS = ["none", "minimal", "full"] as const;
const WATCH_OPTIONS = ["off", "poll", "event"] as const;
type WriteOption = (typeof WRITE_OPTIONS)[number];

type SavedField = keyof LibraryChanges;

/** Shows that a setting is being saved, then briefly that it was saved. */
function SaveMark({ field, saving, saved }: { field: SavedField; saving?: SavedField; saved?: SavedField }) {
  if (saving === field) return <span className="text-xs text-muted">Saving…</span>;
  if (saved !== field) return null;
  return (
    <span className="inline-flex items-center gap-1 text-xs text-calm">
      <Check className="size-3.5" /> Saved
    </span>
  );
}

function LibraryCard({ library }: { library: Library }) {
  const snapshot = useStatus();
  const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
  const view = describeLibrary(library, status, snapshot);
  const actions = useLibraryActions();
  const [stage, setStage] = useState<StageKey | undefined>();
  const [authority, setAuthority] = useState<WriteAuthority>("none");
  const [name, setName] = useState(library.name);
  const [saved, setSaved] = useState<SavedField>();
  const [pendingMode, setPendingMode] = useState<WriteOption>();
  useEffect(() => {
    if (!saved) return;
    const timer = window.setTimeout(() => setSaved(undefined), 2500);
    return () => window.clearTimeout(timer);
  }, [saved]);
  const saving = actions.update.isPending
    ? (Object.keys(actions.update.variables?.changes ?? {})[0] as SavedField | undefined)
    : undefined;
  const update = (changes: LibraryChanges) => {
    const field = Object.keys(changes)[0] as SavedField;
    setSaved(undefined);
    actions.update.mutate({ library, changes }, { onSuccess: () => setSaved(field) });
  };
  const mark = (field: SavedField) => <SaveMark field={field} saving={saving} saved={saved} />;
  const scanning = status?.pipeline?.scan_state === "scanning";
  const failure =
    actions.update.error ??
    actions.remove.error ??
    actions.repairTags.error ??
    actions.cancelScan.error ??
    actions.scan.error ??
    actions.writeTags.error;

  return (
    <Card>
      <CardTitle aside={<span className="truncate text-sm text-muted">{library.root_path}</span>}>
        {library.name}
      </CardTitle>
      <Steps steps={view.steps} selected={stage} onSelect={(key) => setStage(stage === key ? undefined : key)} />
      {stage && (
        <div className="mt-3 rounded-lg bg-raised px-4 py-3 text-sm leading-relaxed text-muted">
          <p className="mb-1 font-medium text-text">{STAGES.find((s) => s.key === stage)?.label}</p>
          {STAGE_EXPLAINERS[stage]}
        </div>
      )}
      <div className="mt-4">
        <LibraryNow library={library} withWrite />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {scanning ? (
          <Button size="sm" onClick={() => actions.cancelScan.mutate(library)}>
            <CircleStop className="size-4" /> Cancel scan
          </Button>
        ) : (
          <Button size="sm" onClick={() => actions.scan.mutate({ library, full: false })} disabled={view.busy}>
            <RefreshCw className="size-4" /> Scan for changes
          </Button>
        )}
        <span className="text-sm text-muted">
          {view.busy && !scanning
            ? "Available when the current step finishes."
            : "Checks for new or changed files. Steps run on their own after."}
        </span>
      </div>
      {failure && (
        <Status kind="error" className="mt-3">
          {failure.message}
        </Status>
      )}
      <p className="mt-3 text-sm text-muted">Select a step to see what it does.</p>

      <Advanced id={`library.${library.library_uuid}`} title="Library controls">
        <div className="flex flex-col gap-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => actions.scan.mutate({ library, full: true })} disabled={view.busy}>
              <RefreshCw className="size-4" /> Full rescan
            </Button>
            <span className="text-muted">Re-reads every file, not only what changed.</span>
            <ConfirmButton
              tone="quiet"
              title="Re-read every file's tags?"
              body="Marks every song for tag re-extraction and runs a full scan. Use it when tags read from files look wrong. ML results are kept. Edits made in Curate that are not written to the files yet are lost."
              confirmLabel="Repair tags"
              onConfirm={() => actions.repairTags.mutate(library)}
              disabled={view.busy}
            >
              <Wrench className="size-4" /> Repair tags
            </ConfirmButton>
          </div>

          <div>
            <p className="mb-1 text-muted">Write tags into files</p>
            <Segmented
              label="Write tags into files"
              labels={WRITE_MODE_LABELS}
              value={library.file_write_mode as WriteOption}
              options={WRITE_OPTIONS}
              disabled={library.file_write_mode === "full" ? [] : (["full"] as const)}
              onChange={(mode) => mode !== library.file_write_mode && setPendingMode(mode)}
            />
            <WriteModeConfirm
              mode={pendingMode}
              library={library.name}
              onCancel={() => setPendingMode(undefined)}
              onConfirm={(mode) => {
                setPendingMode(undefined);
                update({ file_write_mode: mode });
              }}
            />
            <Checkbox
              className="ml-4 inline-flex"
              label="automatically after analysis"
              checked={library.library_auto_write}
              onChange={(event) => update({ library_auto_write: event.target.checked })}
            />
            <span className="ml-3">
              {mark("file_write_mode")}
              {mark("library_auto_write")}
            </span>
            <p className="mt-1 text-muted">
              {WRITE_MODE_HINTS[library.file_write_mode as WriteOption] ?? ""}{" "}
              {library.file_write_mode !== "full" && FULL_WRITE_PENDING}
            </p>
          </div>

          <div>
            <p className="mb-1 text-muted">Write now, with authority</p>
            <div className="flex flex-wrap items-center gap-2">
              <Segmented
                label="Write authority"
                value={authority}
                options={AUTHORITY.map((a) => a.value)}
                onChange={setAuthority}
                labels={Object.fromEntries(AUTHORITY.map((a) => [a.value, a.label]))}
              />
              {authority === "none" ? (
                <Button
                  tone="action"
                  size="sm"
                  onClick={() => actions.writeTags.mutate({ library, authority })}
                  disabled={library.file_write_mode === "none"}
                >
                  Write tags
                </Button>
              ) : (
                <ConfirmButton
                  title={`Write tags with “${AUTHORITY.find((a) => a.value === authority)?.label}”?`}
                  body={`${AUTHORITY.find((a) => a.value === authority)?.hint} This covers every file in ${library.name}.`}
                  confirmLabel="Write tags"
                  tone="quiet"
                  disabled={library.file_write_mode === "none"}
                  onConfirm={() => actions.writeTags.mutate({ library, authority })}
                >
                  Write tags
                </ConfirmButton>
              )}
            </div>
            <p className="mt-1 text-muted">
              {AUTHORITY.find((a) => a.value === authority)?.hint}
              {library.file_write_mode === "none" && " Turn on writing above first."}
            </p>
          </div>

          <div>
            <p className="mb-1 text-muted">Watch for changes</p>
            <Segmented
              label="Watch for changes"
              labels={WATCH_LABELS}
              value={library.watch_mode as (typeof WATCH_OPTIONS)[number]}
              options={WATCH_OPTIONS}
              onChange={(mode) => update({ watch_mode: mode })}
            />
            <span className="ml-3">{mark("watch_mode")}</span>
            <p className="mt-1 text-muted">{WATCH_EXPLAINER}</p>
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <label className="text-muted">
              Name
              <Input value={name} onChange={(event) => setName(event.target.value)} className="ml-2 h-8 w-auto px-2" />
            </label>
            <Button
              size="sm"
              disabled={!name.trim() || name === library.name}
              onClick={() => update({ name: name.trim() })}
            >
              Rename
            </Button>
            {mark("name")}
            <span className="flex-1" />
            <ConfirmButton
              title={`Remove ${library.name}?`}
              body="Nomarr forgets this library and its analysis. Your music files are not touched."
              confirmLabel="Remove library"
              onConfirm={() => actions.remove.mutate(library)}
            >
              <Trash2 className="size-4" /> Remove
            </ConfirmButton>
          </div>
        </div>
      </Advanced>
    </Card>
  );
}

export function Pipeline() {
  const libraries = useLibraries();
  const [adding, setAdding] = useState(false);
  return (
    <AreaPage area="pipeline">
      <div>
        <Sheet
          open={adding}
          onOpenChange={setAdding}
          title="Add a library"
          trigger={
            <Button>
              <Plus className="size-4" /> Add library
            </Button>
          }
        >
          <Setup onDone={() => setAdding(false)} />
        </Sheet>
      </div>
      {libraries.isError && <Status kind="error">{libraries.error.message}</Status>}
      {libraries.data?.map((library) => (
        <LibraryCard key={library.library_uuid} library={library} />
      ))}
    </AreaPage>
  );
}
