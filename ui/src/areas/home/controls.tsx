import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import {
  AUTHORITY_CONFIRM,
  AUTHORITY_OPTIONS,
  AUTO_WRITE_HELP,
  CONTROLS,
  FULL_RESCAN_CONFIRM,
  FULL_WRITE_PENDING,
  SAVED,
  SAVING,
  VRAM_STATUS,
  WATCH_HELP,
  WRITE_MODE_HINTS,
  WRITE_MODE_LABELS,
  searchControl,
  searchStep,
  writeLabel,
  writeNowHelp,
} from "@/copy/pipeline";
import { api, unwrap } from "@/lib/api";
import { useCalibration } from "@/lib/calibration";
import { useConfig, useSetConfig } from "@/lib/config";
import { type Library, type LibraryChanges, useLibraryActions, type WriteAuthority } from "@/lib/libraries";
import { describeLibrary } from "@/lib/stage";
import { useStatus } from "@/lib/status";
import { textSearchState, useTextSearchStatus, useTextSearchWork } from "@/lib/textSearch";
import { useWriteNow } from "@/lib/writeNow";
import { useMutation } from "@tanstack/react-query";
import { Button } from "@/ui/Button";
import { Checkbox } from "@/ui/Checkbox";
import { ConfirmButton } from "@/ui/Confirm";
import { Control } from "@/ui/Control";
import { Select } from "@/ui/Field";
import { Status } from "@/ui/Status";

import { WriteModeConfirm } from "./WriteModeConfirm";

/**
 * The controls of the pipeline's steps. Each is one component, and Home and Settings both import it, so a setting
 * changed in either place is the same setting. Words come from CONTROLS (copy/pipeline.tsx), which Settings search reads.
 */

/** Buttons that start something are at least 44 px tall on a phone (the global min size for touch). */
const TOUCH = "min-h-11";
const SELECT = "h-11 w-auto min-w-36";

type WriteOption = "none" | "minimal" | "full";

function useLibraryView(library: Library) {
  const snapshot = useStatus();
  const status = snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid);
  return { status, view: describeLibrary(library, status, snapshot) };
}

/** A library setting that saves at once, and says so for a moment. */
function useLibrarySetting(library: Library) {
  const actions = useLibraryActions();
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (!saved) return;
    const timer = window.setTimeout(() => setSaved(false), 2500);
    return () => window.clearTimeout(timer);
  }, [saved]);
  const save = (changes: LibraryChanges) => {
    setSaved(false);
    actions.update.mutate({ library, changes }, { onSuccess: () => setSaved(true) });
  };
  const mark = actions.update.isPending ? (
    <span className="text-xs text-muted">{SAVING}</span>
  ) : saved ? (
    <span className="text-xs text-calm">{SAVED}</span>
  ) : null;
  return { save, mark, error: actions.update.error };
}

function Failure({ error }: { error: Error | null | undefined }) {
  return error ? (
    <Status kind="error" className="w-full">
      {error.message}
    </Status>
  ) : null;
}

export function ScanControl({ library }: { library: Library }) {
  const actions = useLibraryActions();
  const { status, view } = useLibraryView(library);
  const scanning = status?.pipeline?.scan_state === "scanning";
  const copy = CONTROLS.scan;
  return (
    <Control id="scan" title={copy.title} help={copy.help}>
      {scanning ? (
        <Button className={TOUCH} onClick={() => actions.cancelScan.mutate(library)}>
          Cancel scan
        </Button>
      ) : (
        <Button
          className={TOUCH}
          disabled={view.busy || actions.scan.isPending}
          onClick={() => actions.scan.mutate({ library, full: false })}
        >
          Scan now
        </Button>
      )}
      <Failure error={actions.scan.error ?? actions.cancelScan.error} />
    </Control>
  );
}

export function WatchControl({ library }: { library: Library }) {
  const { save, mark, error } = useLibrarySetting(library);
  const copy = CONTROLS.watch;
  const mode = library.watch_mode as keyof typeof WATCH_HELP;
  return (
    <Control id="watch" title={copy.title} help={WATCH_HELP[mode] ?? copy.help}>
      {mark}
      <Select
        className={SELECT}
        aria-label={`${copy.title}, ${library.name}`}
        value={library.watch_mode}
        onChange={(event) => save({ watch_mode: event.target.value as LibraryChanges["watch_mode"] })}
      >
        <option value="poll">Poll</option>
        <option value="event">Event</option>
        <option value="off">Off</option>
      </Select>
      <Failure error={error} />
    </Control>
  );
}

export function FullRescanControl({ library }: { library: Library }) {
  const actions = useLibraryActions();
  const { view } = useLibraryView(library);
  const copy = CONTROLS.rescan;
  return (
    <Control id="rescan" title={copy.title} help={copy.help}>
      <ConfirmButton
        tone="quiet"
        title={FULL_RESCAN_CONFIRM.title}
        body={FULL_RESCAN_CONFIRM.body}
        confirmLabel={FULL_RESCAN_CONFIRM.confirm}
        disabled={view.busy}
        onConfirm={() => actions.scan.mutate({ library, full: true })}
      >
        Full rescan…
      </ConfirmButton>
    </Control>
  );
}

export function RepairTagsControl({ library }: { library: Library }) {
  const actions = useLibraryActions();
  const { view } = useLibraryView(library);
  const copy = CONTROLS.repair;
  return (
    <Control id="repair" title={copy.title} help={copy.help}>
      <ConfirmButton
        tone="quiet"
        title="Re-read every file's tags?"
        body="Marks every song for tag re-extraction and runs a full scan. Use it when tags read from files look wrong. ML results are kept. Edits made in Curate that are not written to the files yet are lost."
        confirmLabel="Repair tags"
        disabled={view.busy}
        onConfirm={() => actions.repairTags.mutate(library)}
      >
        Repair…
      </ConfirmButton>
      <Failure error={actions.repairTags.error} />
    </Control>
  );
}

export function WriteModeControl({ library }: { library: Library }) {
  const { save, mark, error } = useLibrarySetting(library);
  const [pending, setPending] = useState<WriteOption>();
  const copy = CONTROLS.writeMode;
  const mode = library.file_write_mode as WriteOption;
  return (
    <Control
      id="writeMode"
      title={copy.title}
      help={
        <>
          {WRITE_MODE_HINTS[mode] ?? copy.help} {mode !== "full" && mode !== "none" && FULL_WRITE_PENDING}
        </>
      }
    >
      {mark}
      <Select
        className={SELECT}
        aria-label={`${copy.title}, ${library.name}`}
        value={mode}
        onChange={(event) => setPending(event.target.value as WriteOption)}
      >
        <option value="none">{WRITE_MODE_LABELS.none}</option>
        <option value="minimal">{WRITE_MODE_LABELS.minimal}</option>
        {mode === "full" && <option value="full">{WRITE_MODE_LABELS.full}</option>}
      </Select>
      <WriteModeConfirm
        mode={pending}
        library={library.name}
        onCancel={() => setPending(undefined)}
        onConfirm={(next) => {
          setPending(undefined);
          save({ file_write_mode: next });
        }}
      />
      <Failure error={error} />
    </Control>
  );
}

/** Shown only while writing is on: with writing off there is nothing to time. */
export function AutoWriteControl({ library }: { library: Library }) {
  const { save, mark, error } = useLibrarySetting(library);
  const copy = CONTROLS.autoWrite;
  if (library.file_write_mode === "none") return null;
  return (
    <Control
      id="autoWrite"
      title={copy.title}
      help={library.library_auto_write ? AUTO_WRITE_HELP.on : AUTO_WRITE_HELP.off}
    >
      {mark}
      <Checkbox
        className="min-h-11 items-center"
        label={copy.words[0]}
        checked={library.library_auto_write}
        onChange={(event) => save({ library_auto_write: event.target.checked })}
      />
      <Failure error={error} />
    </Control>
  );
}

export function WriteNowControl() {
  const write = useWriteNow();
  const copy = CONTROLS.writeNow;
  const total = write.files + write.edits;
  return (
    <Control
      id="writeNow"
      title={copy.title}
      help={write.canWrite ? writeNowHelp(write.files, write.edits) : copy.help}
    >
      <Button className={TOUCH} disabled={total === 0 || write.pending} onClick={() => void write.run()}>
        {total > 0 ? writeLabel(write.files, write.edits) : "Write"}
      </Button>
      <Failure error={write.error} />
    </Control>
  );
}

export function AuthorityControl() {
  const write = useWriteNow();
  const [choice, setChoice] = useState<WriteAuthority>("none");
  const copy = CONTROLS.authority;
  return (
    <Control id="authority" title={copy.title} help={copy.help}>
      <Select
        className={SELECT}
        aria-label={copy.title}
        value={choice}
        onChange={(event) => setChoice(event.target.value as WriteAuthority)}
      >
        {(Object.keys(AUTHORITY_OPTIONS) as WriteAuthority[]).map((value) => (
          <option key={value} value={value}>
            {AUTHORITY_OPTIONS[value]}
          </option>
        ))}
      </Select>
      {choice === "none" ? (
        <Button disabled={write.pending || !write.canWrite} onClick={() => void write.run("none")}>
          Write with this choice
        </Button>
      ) : (
        <ConfirmButton
          tone="quiet"
          title={`Write tags: ${AUTHORITY_OPTIONS[choice].toLowerCase()}?`}
          body={`${AUTHORITY_CONFIRM[choice]} This covers every file in every library that may be written.`}
          confirmLabel="Write tags"
          disabled={write.pending || !write.canWrite}
          onConfirm={() => void write.run(choice)}
        >
          Write with this choice
        </ConfirmButton>
      )}
    </Control>
  );
}

const WORKER_CHOICES = ["1", "2", "3", "4", "5", "6", "7", "8"];

/** How many songs are analysed at once. Empty means Nomarr sizes it to the machine. */
export function WorkersControl() {
  const config = useConfig();
  const save = useSetConfig();
  const copy = CONTROLS.workers;
  const value = config.data?.tagger_worker_count;
  return (
    <Control id="workers" title={copy.title} help={copy.help}>
      {save.isPending && <span className="text-xs text-muted">{SAVING}</span>}
      <Select
        className={SELECT}
        aria-label={copy.title}
        value={value == null ? "" : String(value)}
        disabled={config.isPending}
        onChange={(event) => save.mutate({ key: "tagger_worker_count", value: event.target.value })}
      >
        <option value="">{copy.words[0]}</option>
        {WORKER_CHOICES.map((count) => (
          <option key={count} value={count}>
            {count}
          </option>
        ))}
      </Select>
      <Failure error={config.error ?? save.error} />
    </Control>
  );
}

export function VramControl() {
  const probe = useMutation({ mutationFn: async () => unwrap(await api.POST("/api/web/machine-learning/vram-probe")) });
  const copy = CONTROLS.vram;
  return (
    <Control id="vram" title={copy.title} help={`${copy.help} ${probe.data ? VRAM_STATUS.done : VRAM_STATUS.idle}`}>
      <Button disabled={probe.isPending || !!probe.data} onClick={() => probe.mutate()}>
        Re-measure
      </Button>
      <Failure error={probe.error} />
    </Control>
  );
}

export function CalibrateControl() {
  const { generation, generate } = useCalibration();
  const copy = CONTROLS.calibrate;
  return (
    <Control id="calibrate" title={copy.title} help={copy.help}>
      <Button
        className={TOUCH}
        disabled={generation.data?.is_running || generate.isPending}
        onClick={() => generate.mutate()}
      >
        Measure again
      </Button>
      <Failure error={generate.error} />
    </Control>
  );
}

export function ApplyControl() {
  const { apply, applyNow } = useCalibration();
  const copy = CONTROLS.apply;
  return (
    <Control id="apply" title={copy.title} help={copy.help}>
      <Button
        className={TOUCH}
        disabled={apply.data?.is_running || applyNow.isPending}
        onClick={() => applyNow.mutate()}
      >
        Apply
      </Button>
      <Failure error={applyNow.error} />
    </Control>
  );
}

export function ThresholdsControl() {
  const copy = CONTROLS.thresholds;
  return (
    <Control id="thresholds" title={copy.title} help={copy.help}>
      <Link
        to="/research?tab=thresholds"
        className="inline-flex h-10 items-center justify-center rounded-lg bg-raised px-4 text-sm font-medium hover:bg-hover"
      >
        Open
      </Link>
    </Control>
  );
}

export function PrepareSearchControl({ libraries }: { libraries: readonly Library[] }) {
  const status = useTextSearchStatus();
  const work = useTextSearchWork();
  const copy = CONTROLS.search;
  const data = status.data;
  if (!data) return <Control id="search" title={copy.title} help={copy.help} />;
  if (!data.installed) return <Control id="search" title={copy.title} help={searchControl.notInstalled} />;
  const state = textSearchState(data);
  let help: ReactNode = copy.help;
  let button: ReactNode = null;
  if (state === "stopped") {
    help = searchControl.stoppedHelp;
    button = (
      <Button tone="action" className={TOUCH} disabled={work.build.isPending} onClick={() => work.build.mutate()}>
        Continue
      </Button>
    );
  } else if (state === "gave-up" || state === "only-unreadable") {
    help = state === "gave-up" ? searchStep.gaveUp : searchStep.unreadable(data.unreadable);
    button = (
      <Button tone="action" className={TOUCH} disabled={work.build.isPending} onClick={() => work.build.mutate()}>
        Try again
      </Button>
    );
  } else if (state !== "none-analysed") {
    help = state === "ready" ? searchControl.readyByItself(data.with_vector) : copy.help;
    button = (
      <Button className={TOUCH} disabled={work.stop.isPending} onClick={() => work.stop.mutate()}>
        Stop
      </Button>
    );
  }
  const lacking = data.libraries
    .map((entry) => ({ entry, name: libraries.find((l) => l.library_uuid === entry.library_uuid)?.name }))
    .filter((item) => item.name && item.entry.missing + item.entry.unreadable > 0);
  return (
    <>
      <Control id="search" title={copy.title} help={help}>
        {button}
        <Failure error={work.build.error ?? work.stop.error} />
      </Control>
      {libraries.length > 1 && lacking.length > 0 && (
        <p className="pb-2 text-sm text-muted">
          {lacking.map(({ entry, name }) => searchStep.perLibrary(name!, entry.missing + entry.unreadable)).join(". ")}.
        </p>
      )}
    </>
  );
}
