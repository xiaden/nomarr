import { Check, CircleStop, Plus, RefreshCw, Trash2, Wrench } from "lucide-react";
import { Dialog } from "radix-ui";
import { useEffect, useState } from "react";

import { AreaPage } from "@/areas/AreaPage";
import { FULL_WRITE_PENDING, STAGE_EXPLAINERS, WATCH_EXPLAINER } from "@/copy/pipeline";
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
import { Advanced, Explain } from "@/ui/Layers";
import { StageSteps } from "@/ui/Progress";

import { LibraryNow } from "./LibraryNow";
import { Setup } from "./Setup";

const AUTHORITY: { value: WriteAuthority; label: string; hint: string }[] = [
  { value: "none", label: "Normal", hint: "Write pending tags; skip files changed outside Nomarr." },
  {
    value: "files",
    label: "Trust files",
    hint: "Re-baseline files that changed elsewhere but hold the same audio, then write.",
  },
  {
    value: "database",
    label: "Trust Nomarr",
    hint: "Refresh Nomarr's record from same-audio files that changed elsewhere.",
  },
];

function Choice<T extends string>({
  value,
  options,
  onChange,
  labels,
  disabled = [],
}: {
  value: T;
  options: readonly T[];
  onChange: (v: T) => void;
  labels?: Partial<Record<T, string>>;
  disabled?: readonly T[];
}) {
  return (
    <div className="inline-flex gap-1 rounded-lg bg-raised p-1">
      {options.map((option) => (
        <button
          key={option}
          type="button"
          onClick={() => onChange(option)}
          disabled={disabled.includes(option)}
          className={`rounded-md px-3 py-1 text-sm capitalize disabled:cursor-not-allowed disabled:opacity-40 ${value === option ? "bg-surface text-text shadow" : "text-muted hover:text-text"}`}
        >
          {labels?.[option] ?? option}
        </button>
      ))}
    </div>
  );
}

type SavedField = keyof LibraryChanges;

/** Shows that a setting is being saved, then briefly that it was saved. */
function SaveMark({ field, saving, saved }: { field: SavedField; saving?: SavedField; saved?: SavedField }) {
  if (saving === field) return <span className="text-xs text-faint">Saving…</span>;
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
  const failure = actions.update.error ?? actions.remove.error ?? actions.repairTags.error ?? actions.cancelScan.error;

  return (
    <Card>
      <CardTitle aside={<span className="truncate text-sm text-faint">{library.root_path}</span>}>
        {library.name}
      </CardTitle>
      <StageSteps steps={view.steps} selected={stage} onSelect={(key) => setStage(stage === key ? undefined : key)} />
      {stage && (
        <div className="mt-3 rounded-lg border-l-2 border-accent/60 bg-raised/60 px-4 py-3 text-sm leading-relaxed text-muted">
          <p className="mb-1 font-medium text-text">{STAGES.find((s) => s.key === stage)?.label}</p>
          {STAGE_EXPLAINERS[stage]}
        </div>
      )}
      <div className="mt-4">
        <LibraryNow library={library} />
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button size="sm" onClick={() => actions.scan.mutate({ library, full: false })} disabled={view.busy}>
          <RefreshCw className="size-4" /> Scan for changes
        </Button>
      </div>
      {!stage && (
        <Explain id="pipeline.steps" title="What are these steps?">
          Click any step above to see what it does. The steps run in order, on their own, whenever there is new work.
        </Explain>
      )}

      <Advanced id={`library.${library.library_uuid}`} title="Library controls">
        <div className="flex flex-col gap-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => actions.scan.mutate({ library, full: true })} disabled={view.busy}>
              <RefreshCw className="size-4" /> Full rescan
            </Button>
            <Button size="sm" onClick={() => actions.cancelScan.mutate(library)} disabled={!scanning}>
              <CircleStop className="size-4" /> Cancel scan
            </Button>
            <ConfirmButton
              tone="quiet"
              title="Re-read every file's tags?"
              body="Marks every song for tag re-extraction and runs a full scan. Use it when tags read from files look wrong. ML results are kept."
              confirmLabel="Repair tags"
              onConfirm={() => actions.repairTags.mutate(library)}
              disabled={view.busy}
            >
              <Wrench className="size-4" /> Repair tags
            </ConfirmButton>
          </div>

          <div>
            <p className="mb-1 text-muted">Write tags into files</p>
            <Choice
              value={library.file_write_mode as "none" | "minimal" | "full"}
              options={["none", "minimal", "full"] as const}
              disabled={library.file_write_mode === "full" ? [] : (["full"] as const)}
              onChange={(mode) => update({ file_write_mode: mode })}
            />
            <label className="ml-4 inline-flex items-center gap-2">
              <input
                type="checkbox"
                className="accent-[var(--accent)]"
                checked={library.library_auto_write}
                onChange={(event) => update({ library_auto_write: event.target.checked })}
              />
              automatically after analysis
            </label>
            <span className="ml-3">
              {mark("file_write_mode")}
              {mark("library_auto_write")}
            </span>
            <p className="mt-1 text-faint">{FULL_WRITE_PENDING}</p>
          </div>

          <div>
            <p className="mb-1 text-muted">Write now, with authority</p>
            <div className="flex flex-wrap items-center gap-2">
              <Choice
                value={authority}
                options={AUTHORITY.map((a) => a.value)}
                onChange={setAuthority}
                labels={Object.fromEntries(AUTHORITY.map((a) => [a.value, a.label]))}
              />
              <Button
                size="sm"
                onClick={() => actions.writeTags.mutate({ library, authority })}
                disabled={library.file_write_mode === "none"}
              >
                Write tags
              </Button>
            </div>
            <p className="mt-1 text-faint">{AUTHORITY.find((a) => a.value === authority)?.hint}</p>
          </div>

          <div>
            <p className="mb-1 text-muted">Watch for changes</p>
            <Choice
              value={library.watch_mode as "off" | "poll" | "event"}
              options={["off", "poll", "event"] as const}
              onChange={(mode) => update({ watch_mode: mode })}
            />
            <span className="ml-3">{mark("watch_mode")}</span>
            <p className="mt-1 text-faint">{WATCH_EXPLAINER}</p>
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <label className="text-muted">
              Name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                className="ml-2 h-8 rounded-lg border border-line bg-bg px-2 text-text outline-none focus:border-accent"
              />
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
          {failure && <p className="text-alert">{failure.message}</p>}
        </div>
      </Advanced>
    </Card>
  );
}

export function Pipeline() {
  const libraries = useLibraries();
  const [adding, setAdding] = useState(false);
  return (
    <AreaPage title="Pipeline" blurb="Libraries, scans, analysis and tag writing">
      <div>
        <Dialog.Root open={adding} onOpenChange={setAdding}>
          <Dialog.Trigger asChild>
            <Button tone="primary">
              <Plus className="size-4" /> Add library
            </Button>
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
            <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[min(94vw,36rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-card border border-line bg-surface p-6">
              <Dialog.Title className="mb-4 text-lg font-semibold">Add a library</Dialog.Title>
              <Setup onDone={() => setAdding(false)} />
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
      {libraries.isError && <p className="text-alert">{libraries.error.message}</p>}
      {libraries.data?.map((library) => (
        <LibraryCard key={library.library_uuid} library={library} />
      ))}
    </AreaPage>
  );
}
