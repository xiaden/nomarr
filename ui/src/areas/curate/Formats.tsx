import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Eraser, Play, Send, Square } from "lucide-react";
import { useDeferredValue, useEffect, useRef, useState } from "react";

import { CLEAN_TAGS_HOW, FORMATS_HOW, FORMATS_INTRO, FORMATS_WARNING, REACQUIRE_INTRO } from "@/copy/curate";
import { LINE_TITLE, OUTCOME_COUNTS, OUTCOME_LABEL, SEND_ALL_BODY, SEND_LABEL } from "@/copy/lidarr";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { useConfig, useSetConfig } from "@/lib/config";
import { useLibraries, type Library } from "@/lib/libraries";
import {
  lineIsBusy,
  useLidarrLine,
  useLidarrReady,
  useSendAllToLidarr,
  useSendToLidarr,
  useStopLidarrLine,
  type LidarrLine,
} from "@/lib/lidarr";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input, Label, Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { ProgressBar } from "@/ui/Progress";
import { songLabel, toPlayable } from "@/lib/songs";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";
import { Checkbox } from "@/ui/Checkbox";

type Plan = components["schemas"]["ConversionPlanResponse"];
type Result = components["schemas"]["ConversionResultResponse"];
type CleanResult = components["schemas"]["TagCleanResultResponse"];

const TARGETS = [
  { value: "opus", label: "Opus" },
  { value: "aac", label: "AAC (.m4a)" },
  { value: "mp3", label: "MP3" },
  { value: "flac", label: "FLAC" },
];

function bytes(count: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = count;
  let unit = 0;
  while (Math.abs(value) >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit >= 3 ? 1 : 0)} ${units[unit]}`;
}

function plural(count: number, word: string): string {
  return `${formatCount(count)} ${word}${count === 1 ? "" : "s"}`;
}

function errorText(error: unknown, response: Response): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if ((detail as { code?: string } | undefined)?.code === "LIBRARY_OPERATION_CONFLICT")
    return "This library is busy: a scan or tag write is running or unfinished. Try again once it's done.";
  return `Request failed (${response.status})`;
}

// ---------------------------------------------------------------------------
// Policy
// ---------------------------------------------------------------------------

type PolicyField =
  | { key: string; label: string; help: string; kind: "boolean" }
  | { key: string; label: string; help: string; kind: "number" | "text"; placeholder?: string }
  | { key: string; label: string; help: string; kind: "select"; options: { value: string; label: string }[] };

const MAIN_FIELDS: PolicyField[] = [
  {
    key: "format_target",
    label: "Convert to",
    help: "The one format every converted file ends up in.",
    kind: "select",
    options: TARGETS,
  },
  {
    key: "format_target_kbps",
    label: "Bitrate (kbps)",
    help: "Variable bitrate for Opus; ignored for FLAC.",
    kind: "number",
  },
  {
    key: "format_convert_lossless",
    label: "Convert lossless files",
    help: "FLAC, ALAC, WAV and the like.",
    kind: "boolean",
  },
  {
    key: "format_convert_lossy",
    label: "Convert lossy files",
    help: "MP3, AAC, Vorbis and the like. Never into FLAC: that would only make them bigger.",
    kind: "boolean",
  },
];

const MORE_FIELDS: PolicyField[] = [
  {
    key: "format_skip_lossy_below_kbps",
    label: "Keep lossy files under (kbps)",
    help: "Lossy files under this bitrate are left as they are. 0 converts them all.",
    kind: "number",
  },
  {
    key: "format_downmix_stereo",
    label: "Downmix to stereo",
    help: "Files with more than two channels become stereo.",
    kind: "boolean",
  },
  {
    key: "format_reacquire_kbps",
    label: "Re-acquire under (kbps)",
    help: 'Per source format; a lossy file under its number is flagged for re-acquiring. "other" covers the rest.',
    kind: "text",
    placeholder: "mp3:224, aac:192, vorbis:192, opus:160, other:256",
  },
  {
    key: "format_reacquire_cutoff_khz",
    label: "Re-acquire when sound stops under (kHz)",
    help: "Catches files transcoded from a worse source. 0 turns the check off.",
    kind: "number",
  },
  {
    key: "format_workers",
    label: "Files at a time",
    help: "Conversions run in parallel; each uses about one CPU core.",
    kind: "number",
  },
];

function PolicyRow({
  field,
  value,
  draft,
  onDraft,
}: {
  field: PolicyField;
  value: unknown;
  draft?: string;
  onDraft: (value: string) => void;
}) {
  const id = `format-${field.key}`;
  if (field.kind === "boolean") {
    const checked = draft !== undefined ? draft === "true" : value === true;
    return (
      <Checkbox
        id={id}
        label={field.label}
        hint={field.help}
        checked={checked}
        onChange={(event) => onDraft(String(event.target.checked))}
      />
    );
  }
  const shown = draft ?? (value == null ? "" : String(value));
  return (
    <div className="grid gap-1 py-2 sm:grid-cols-[16rem_1fr] sm:gap-4">
      <label htmlFor={id} className="pt-2">
        {field.label}
      </label>
      <div>
        {field.kind === "select" ? (
          <Select id={id} value={shown} onChange={(event) => onDraft(event.target.value)}>
            {field.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        ) : (
          <Input
            id={id}
            type={field.kind === "number" ? "number" : "text"}
            placeholder={field.kind === "text" ? field.placeholder : undefined}
            value={shown}
            onChange={(event) => onDraft(event.target.value)}
          />
        )}
        <p className="mt-1 text-sm text-muted">{field.help}</p>
      </div>
    </div>
  );
}

function Policy({ disabled }: { disabled: boolean }) {
  const config = useConfig();
  const save = useSetConfig();
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const dirty = Object.keys(draft).length > 0;

  async function saveAll() {
    for (const [key, value] of Object.entries(draft)) await save.mutateAsync({ key, value });
    setDraft({});
    void queryClient.invalidateQueries({ queryKey: ["formats", "plan"] });
  }

  const rows = (fields: PolicyField[]) => (
    <div className="divide-y divide-line">
      {fields.map((field) => (
        <PolicyRow
          key={field.key}
          field={field}
          value={config.data?.[field.key]}
          draft={draft[field.key]}
          onDraft={(value) => setDraft({ ...draft, [field.key]: value })}
        />
      ))}
    </div>
  );

  return (
    <Card>
      <CardTitle>What to convert to</CardTitle>
      {rows(MAIN_FIELDS)}
      <Advanced id="curate.formats.more" title="Re-acquire bars and more">
        {rows(MORE_FIELDS)}
      </Advanced>
      {dirty && (
        <div className="mt-3 flex items-center gap-2">
          <Button tone="primary" size="sm" disabled={save.isPending || disabled} onClick={saveAll}>
            Save
          </Button>
          <Button tone="ghost" size="sm" onClick={() => setDraft({})}>
            Discard
          </Button>
          {disabled && <span className="text-sm text-muted">Wait for the running conversion to finish.</span>}
        </div>
      )}
      {save.isError && (
        <Status kind="error" className="mt-2">
          {save.error.message}
        </Status>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Plan
// ---------------------------------------------------------------------------

function PlanView({ plan }: { plan: Plan }) {
  const saved = plan.bytes_now - plan.bytes_after;
  return (
    <>
      <p>
        <b>{plural(plan.convert, "file")}</b> of {formatCount(plan.songs)} would become {plan.target}
        {plan.convert > 0 && (
          <>
            : about {bytes(plan.bytes_now)} → {bytes(plan.bytes_after)}
            {saved > 0 ? ` (${bytes(saved)} saved)` : saved < 0 ? ` (${bytes(-saved)} more)` : ""}
          </>
        )}
        .{" "}
        {plan.reacquire > 0 && (
          <>
            About {plural(plan.reacquire, "file")} look{plan.reacquire === 1 ? "s" : ""} worth re-acquiring.
          </>
        )}
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-muted">
            <tr>
              <th className="py-1 pr-3 font-normal">Now</th>
              <th className="py-1 pr-3 font-normal">Songs</th>
              <th className="py-1 pr-3 font-normal">What happens</th>
              <th className="py-1 pr-3 text-right font-normal">Size now</th>
              <th className="py-1 pr-3 text-right font-normal">After</th>
              <th className="py-1 text-right font-normal">Re-acquire</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {plan.groups.map((group) => (
              <tr
                key={`${group.source}-${group.action}-${group.reason}`}
                className={group.action === "skip" ? "text-muted" : undefined}
              >
                <td className="py-1.5 pr-3">
                  {group.source}
                  {group.lossless && <span className="ml-1 text-xs text-muted">lossless</span>}
                </td>
                <td className="py-1.5 pr-3 tabular-nums">{formatCount(group.songs)}</td>
                <td className="py-1.5 pr-3">{group.action === "convert" ? group.reason : `kept: ${group.reason}`}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{bytes(group.bytes_now)}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">
                  {group.action === "convert" ? bytes(group.bytes_after) : "—"}
                </td>
                <td className="py-1.5 text-right tabular-nums">{group.reacquire || ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {plan.files.length > 0 && (
        <Advanced
          id="curate.formats.files"
          title={`Files to convert${plan.files_truncated ? ` (first ${plan.files.length})` : ""}`}
        >
          <ul className="max-h-80 overflow-y-auto text-sm">
            {plan.files.map((file) => (
              <li key={file.path} className="flex gap-3 py-0.5">
                <span className="min-w-0 flex-1 truncate" title={file.path}>
                  {file.path}
                </span>
                <span className="shrink-0 text-muted">
                  {file.source}
                  {file.estimated_kbps != null && ` ~${file.estimated_kbps}k`}
                </span>
                {file.reacquire && (
                  <Status kind="error" className="shrink-0">
                    {file.reacquire}
                  </Status>
                )}
              </li>
            ))}
          </ul>
        </Advanced>
      )}
    </>
  );
}

function CleanResultView({ result }: { result: CleanResult }) {
  const parts = [
    `${plural(result.cleaned, "file")} cleaned of ${formatCount(result.files)} checked`,
    result.skipped > 0 && `${formatCount(result.skipped)} changed since the last scan (rescan, then run again)`,
    result.failed > 0 && `${formatCount(result.failed)} failed`,
    result.busy > 0 && `${formatCount(result.busy)} busy (the next run picks them up)`,
  ].filter(Boolean);
  return (
    <div className="text-sm">
      <p>
        Last clean{result.cancelled ? " (stopped)" : ""}: {parts.join(", ")}.
      </p>
      {Object.keys(result.removed).length > 0 && (
        <p className="mt-1 text-muted">
          Removed:{" "}
          {Object.entries(result.removed)
            .map(([name, count]) => `${name} (${formatCount(count)})`)
            .join(", ")}
        </p>
      )}
      {result.renamed > 0 && (
        <p className="mt-1 text-muted">MusicBrainz tags renamed in {plural(result.renamed, "file")}.</p>
      )}
      {result.failures.length > 0 && (
        <Advanced id="curate.formats.clean-failures" title={`Failures (${formatCount(result.failed)})`}>
          <ul className="max-h-64 overflow-y-auto">
            {result.failures.map((failure) => (
              <li key={failure.path} className="py-0.5">
                <span className="break-all">{failure.path}</span> <Status kind="error">— {failure.reason}</Status>
              </li>
            ))}
          </ul>
        </Advanced>
      )}
    </div>
  );
}

function ResultView({ result, error }: { result: Result | null | undefined; error: string | null | undefined }) {
  if (error) return <Status kind="error">The last run stopped with an error: {error}</Status>;
  if (!result) return null;
  const parts = [
    `${plural(result.converted, "file")} converted`,
    result.skipped > 0 && `${formatCount(result.skipped)} kept`,
    result.failed > 0 && `${formatCount(result.failed)} failed`,
    result.busy > 0 && `${formatCount(result.busy)} busy (the next run picks them up)`,
    result.flagged > 0 && `${formatCount(result.flagged)} flagged to re-acquire`,
  ].filter(Boolean);
  return (
    <div className="text-sm">
      <p>
        Last run{result.cancelled ? " (stopped)" : ""}: {parts.join(", ")}.
        {result.converted > 0 && ` ${bytes(result.bytes_before)} → ${bytes(result.bytes_after)}.`}
      </p>
      {Object.keys(result.skip_reasons).length > 0 && (
        <ul className="mt-1 text-muted">
          {Object.entries(result.skip_reasons).map(([reason, count]) => (
            <li key={reason}>
              {formatCount(count)} · {reason}
            </li>
          ))}
        </ul>
      )}
      {result.failures.length > 0 && (
        <Advanced id="curate.formats.failures" title={`Failures (${formatCount(result.failed)})`}>
          <ul className="max-h-64 overflow-y-auto">
            {result.failures.map((failure) => (
              <li key={failure.path} className="py-0.5">
                <span className="break-all">{failure.path}</span> <Status kind="error">— {failure.reason}</Status>
              </li>
            ))}
          </ul>
        </Advanced>
      )}
    </div>
  );
}

/** Pick a library (and optionally a folder), see what would happen, then run it. */
export function Formats() {
  const libraries = useLibraries();
  const [libraryId, setLibraryId] = useState("");
  const [folder, setFolder] = useState("");
  const deferredFolder = useDeferredValue(folder.trim());
  const queryClient = useQueryClient();
  const library: Library | undefined =
    libraries.data?.find((item) => item.library_id === libraryId) ?? libraries.data?.[0];
  const libraryKey = library?.library_id ?? "";

  const status = useQuery({
    queryKey: ["formats", "status", libraryKey],
    enabled: Boolean(libraryKey),
    queryFn: async () =>
      unwrap(await api.GET("/api/web/format-conversion/status", { params: { query: { library: libraryKey } } })),
    refetchInterval: (query) => (query.state.data?.running ? 1500 : false),
  });
  const running = status.data?.running ?? false;

  const plan = useQuery({
    queryKey: ["formats", "plan", libraryKey, deferredFolder],
    enabled: Boolean(libraryKey) && !running,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/format-conversion/plan", {
          params: { query: { library: libraryKey, folder: deferredFolder || undefined } },
        }),
      ),
  });

  // When a run finishes, the plan and the re-acquire list are out of date.
  const wasRunning = useRef(false);
  useEffect(() => {
    if (wasRunning.current && !running) {
      void queryClient.invalidateQueries({ queryKey: ["formats", "plan"] });
      void queryClient.invalidateQueries({ queryKey: ["formats", "reacquire"] });
      void queryClient.invalidateQueries({ queryKey: ["curate"] });
    }
    wasRunning.current = running;
  }, [running, queryClient]);

  const start = useMutation({
    mutationFn: async () => {
      const result = await api.POST("/api/web/format-conversion/start", {
        body: { library: libraryKey, folder: deferredFolder || undefined },
      });
      if (result.error !== undefined || result.data === undefined)
        throw new Error(errorText(result.error, result.response));
      return result.data;
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["formats", "status", libraryKey] }),
  });
  const clean = useMutation({
    mutationFn: async () => {
      const result = await api.POST("/api/web/format-conversion/clean-tags", {
        body: { library: libraryKey, folder: deferredFolder || undefined },
      });
      if (result.error !== undefined || result.data === undefined)
        throw new Error(errorText(result.error, result.response));
      return result.data;
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["formats", "status", libraryKey] }),
  });
  const cancel = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/web/format-conversion/cancel", { body: { library: libraryKey } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["formats", "status", libraryKey] }),
  });

  const progress = status.data?.progress;
  const target =
    TARGETS.find((item) => item.value === plan.data?.target)?.label ?? plan.data?.target ?? "the target format";

  if (libraries.isSuccess && libraries.data.length === 0) {
    return (
      <Card>
        <p className="text-muted">Add a library first.</p>
      </Card>
    );
  }

  return (
    <>
      <Card>
        <p className="text-sm text-muted">{FORMATS_INTRO}</p>
        <Explain id="curate.formats.how" title="What gets converted, and what gets flagged">
          {FORMATS_HOW}
        </Explain>
      </Card>
      <Policy disabled={running} />
      <Card>
        <CardTitle>Convert</CardTitle>
        <div className="flex flex-wrap gap-3">
          <Label text="Library" className="w-56">
            <Select value={libraryKey} disabled={running} onChange={(event) => setLibraryId(event.target.value)}>
              {libraries.data?.map((item) => (
                <option key={item.library_id} value={item.library_id}>
                  {item.name}
                </option>
              ))}
            </Select>
          </Label>
          <Label text="Only this folder (optional)" className="min-w-64 flex-1">
            <Input
              value={folder}
              disabled={running}
              placeholder="e.g. Artist/Album — blank for the whole library"
              onChange={(event) => setFolder(event.target.value)}
            />
          </Label>
        </div>

        <div className="mt-4">
          {running ? (
            <div className="space-y-2">
              <ProgressBar done={progress?.done ?? 0} total={progress?.total ?? 0} />
              <p className="text-sm text-muted">
                {progress?.total != null
                  ? `${formatCount(progress.done)} of ${formatCount(progress.total)}`
                  : "Starting…"}
                {progress?.kind === "clean" ? " checked" : ""}
                {progress?.converted != null && ` · ${formatCount(progress.converted)} converted`}
                {progress?.cleaned != null && ` · ${formatCount(progress.cleaned)} cleaned`}
                {(progress?.failed ?? 0) > 0 && ` · ${formatCount(progress?.failed)} failed`}
                {(progress?.flagged ?? 0) > 0 && ` · ${formatCount(progress?.flagged)} flagged`}
              </p>
              {progress?.current && (
                <p className="truncate text-xs text-muted" title={progress.current}>
                  {progress.current}
                </p>
              )}
              <Button size="sm" tone="ghost" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
                <Square className="size-4" /> Stop after the current files
              </Button>
            </div>
          ) : plan.isPending ? (
            <Status kind="loading">Working out the plan…</Status>
          ) : plan.isError ? (
            <Status kind="error">{plan.error.message}</Status>
          ) : (
            <>
              <PlanView plan={plan.data} />
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <ConfirmButton
                  title={`Convert ${plural(plan.data.convert, "file")} to ${target}?`}
                  body={FORMATS_WARNING}
                  confirmLabel="Convert"
                  disabled={plan.data.convert === 0 || start.isPending}
                  onConfirm={() => start.mutate()}
                >
                  <Play className="size-4" /> Convert
                </ConfirmButton>
                <span className="text-sm text-muted">{FORMATS_WARNING}</span>
              </div>
            </>
          )}
          {start.isError && (
            <Status kind="error" className="mt-2">
              {start.error.message}
            </Status>
          )}
          {cancel.isError && (
            <Status kind="error" className="mt-2">
              {cancel.error.message}
            </Status>
          )}
        </div>

        {!running && (status.data?.result || status.data?.error) && (
          <div className="mt-4 border-t border-line pt-3">
            <ResultView result={status.data.result} error={status.data.error} />
          </div>
        )}
      </Card>
      <Card>
        <CardTitle>Clean format-specific tags</CardTitle>
        <p className="text-sm text-muted">
          Remove tags that belong to another file format, such as an M4A&rsquo;s <code>major_brand</code> or
          iTunes&rsquo; <code>iTunSMPB</code> left in an Opus or FLAC file. Uses the library and folder chosen above.
        </p>
        <Explain id="curate.formats.clean" title="Which tags go?">
          {CLEAN_TAGS_HOW}
        </Explain>
        <div className="mt-3">
          <ConfirmButton
            tone="quiet"
            title="Clean format-specific tags?"
            body={CLEAN_TAGS_HOW}
            confirmLabel="Clean"
            disabled={running || !libraryKey || clean.isPending}
            onConfirm={() => clean.mutate()}
          >
            <Eraser className="size-4" /> Clean format-specific tags
          </ConfirmButton>
        </div>
        {clean.isError && (
          <Status kind="error" className="mt-2">
            {clean.error.message}
          </Status>
        )}
        {!running && status.data?.clean_result && (
          <div className="mt-4 border-t border-line pt-3">
            <CleanResultView result={status.data.clean_result} />
          </div>
        )}
      </Card>
    </>
  );
}

// ---------------------------------------------------------------------------
// Re-acquire
// ---------------------------------------------------------------------------

const REACQUIRE_PAGE = 200;

/** How often the list itself is read again while songs are sent; the line's latest outcomes fill the time between. */
const LIST_REFRESH_MS = 60_000;

/** Songs flagged during conversion as worth finding a better copy of, grouped by why. */
export function Reacquire() {
  const queryClient = useQueryClient();
  const [typed, setTyped] = useState("");
  const search = useDeferredValue(typed.trim());
  // The optional Lidarr connection: nothing below mentions Lidarr unless Settings has it on and complete.
  const lidarr = useLidarrReady();
  const line = useLidarrLine(lidarr);
  const refetchInterval = lidarr && lineIsBusy(line.data) ? LIST_REFRESH_MS : false;
  // The first page of every reason; each group pages through the rest of its songs on its own.
  const list = useQuery({
    queryKey: ["formats", "reacquire", "first", search],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/format-conversion/reacquire", {
          params: { query: { limit: REACQUIRE_PAGE, search } },
        }),
      ),
    placeholderData: keepPreviousData,
    refetchInterval,
  });
  const dismiss = useMutation({
    mutationFn: async (songId: string) =>
      unwrap(await api.POST("/api/web/format-conversion/reacquire/dismiss", { body: { song_id: songId } })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["formats", "reacquire"] });
      void queryClient.invalidateQueries({ queryKey: ["curate", "pending"] });
    },
  });
  const send = useSendToLidarr();
  const sendAll = useSendAllToLidarr();
  const latest = new Map((line.data?.recent ?? []).map((request) => [request.song_id, request]));

  return (
    <>
      <Card>
        <p className="text-sm text-muted">{REACQUIRE_INTRO}</p>
        <Input
          type="search"
          className="mt-3 max-w-md"
          maxLength={200}
          aria-label="Search the songs to re-acquire"
          placeholder="Search by song, artist, album or folder"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </Card>
      {list.isPending && (
        <Card>
          <Status kind="loading">Loading the flagged songs…</Status>
        </Card>
      )}
      {list.isError && (
        <Card>
          <Status kind="error">{list.error.message}</Status>
        </Card>
      )}
      {list.isSuccess && list.data.groups.length === 0 && (
        <Card>
          <Status kind="empty">{search ? `No flagged song matches "${search}".` : "Nothing flagged."}</Status>
        </Card>
      )}
      {dismiss.isError && (
        <Card>
          <Status kind="error">{dismiss.error.message}</Status>
        </Card>
      )}
      {lidarr && (send.error ?? sendAll.error) && (
        <Card>
          <Status kind="error">{(send.error ?? sendAll.error)!.message}</Status>
        </Card>
      )}
      {lidarr && line.data && <LidarrLineCard line={line.data} />}
      {list.data?.groups.map((group) => (
        <ReacquireGroupCard
          key={`${group.reason} ${search}`}
          group={group}
          search={search}
          dismissing={dismiss.isPending}
          onDismiss={(songId) => dismiss.mutate(songId)}
          refetchInterval={refetchInterval}
          lidarr={
            lidarr
              ? {
                  latest,
                  sending: send.isPending || sendAll.isPending,
                  onSend: (songId) => send.mutate(songId),
                  onSendAll: () => sendAll.mutate({ reason: group.reason, search }),
                }
              : undefined
          }
        />
      ))}
    </>
  );
}

type ReacquireGroup = components["schemas"]["ReacquireResponse"]["groups"][number];

/** One reason's songs: the first page from the list, then "show more" pages by offset until all are shown. */
type LidarrRequest = components["schemas"]["LidarrRequestResponse"];

/** The songs sent to Lidarr as a whole: how many wait, what is being worked on, and what came of the rest. */
function LidarrLineCard({ line }: { line: LidarrLine }) {
  const stop = useStopLidarrLine();
  const counted = OUTCOME_COUNTS.filter(([outcome]) => line.counts[outcome]);
  if (!lineIsBusy(line) && counted.length === 0) return null;
  const canStop = line.waiting_songs > 0 || Boolean(line.counts.artist_added || line.counts.matched);
  return (
    <Card>
      <CardTitle
        aside={
          canStop && (
            <Button size="sm" tone="ghost" disabled={stop.isPending} onClick={() => stop.mutate()}>
              <Square className="size-4" /> Stop
            </Button>
          )
        }
      >
        {LINE_TITLE}
      </CardTitle>
      <div className="space-y-1 text-sm" role="status" aria-live="polite">
        {line.waiting_songs > 0 && (
          <p>
            {plural(line.waiting_songs, "song")} in {plural(line.waiting_albums, "album")} still waiting.
          </p>
        )}
        {line.held && line.waiting_songs > 0 ? (
          <p>On hold: {line.held}. Nomarr tries again every minute.</p>
        ) : (
          line.current && <p className="truncate">Working on {line.current}</p>
        )}
      </div>
      {counted.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {counted.map(([outcome, label]) => (
            <li key={outcome}>
              <span className="tabular-nums">{formatCount(line.counts[outcome])}</span> {label}
            </li>
          ))}
        </ul>
      )}
      {stop.isError && <Status kind="error">{stop.error.message}</Status>}
    </Card>
  );
}

/** Present only while the Lidarr connection is on: what was sent, and how to send more. */
interface LidarrRow {
  latest: Map<string, LidarrRequest>;
  sending: boolean;
  onSend: (songId: string) => void;
  onSendAll: () => void;
}

/** A song can be sent when it was never sent, or the last try did not work. */
const SENDABLE = new Set(["failed", "dropped", "no_lossless", "other_edition", "not_in_lidarr", "changed"]);

function ReacquireGroupCard({
  group,
  search,
  dismissing,
  onDismiss,
  refetchInterval,
  lidarr,
}: {
  group: ReacquireGroup;
  search: string;
  dismissing: boolean;
  onDismiss: (songId: string) => void;
  refetchInterval: number | false;
  lidarr?: LidarrRow;
}) {
  const [wantMore, setWantMore] = useState(false);
  const more = useInfiniteQuery({
    queryKey: ["formats", "reacquire", "more", group.reason, search],
    enabled: wantMore,
    refetchInterval,
    initialPageParam: REACQUIRE_PAGE,
    queryFn: async ({ pageParam }) => {
      const data = unwrap(
        await api.GET("/api/web/format-conversion/reacquire", {
          params: { query: { reason: group.reason, offset: pageParam, limit: REACQUIRE_PAGE, search } },
        }),
      );
      return data.groups[0]?.songs ?? [];
    },
    getNextPageParam: (last, pages) =>
      last.length < REACQUIRE_PAGE ? undefined : REACQUIRE_PAGE + pages.length * REACQUIRE_PAGE,
  });
  // A dismiss shifts every later song up one place while the pages refetch, so a song can briefly
  // sit in two pages; it is shown once.
  const seen = new Set<string>();
  const songs = [...group.songs, ...(wantMore ? (more.data?.pages.flat() ?? []) : [])].filter(
    (song) => !seen.has(song.file_id) && seen.add(song.file_id),
  );
  const fetching = more.isFetching;

  return (
    <Card className="p-0">
      <div className="border-b border-line px-4 py-3">
        <CardTitle
          aside={
            <span className="flex items-center gap-2 text-sm text-muted">
              {lidarr && group.sendable > 0 && (
                <ConfirmButton
                  tone="quiet"
                  title={`Send ${plural(group.sendable, "song")} to Lidarr?`}
                  body={SEND_ALL_BODY}
                  confirmLabel="Send all"
                  disabled={lidarr.sending}
                  onConfirm={lidarr.onSendAll}
                >
                  <Send className="size-4" /> {SEND_LABEL}: all {formatCount(group.sendable)}
                </ConfirmButton>
              )}
              {formatCount(group.total)}
            </span>
          }
        >
          {group.reason}
        </CardTitle>
      </div>
      <ul className="divide-y divide-line">
        {songs.map((song) => {
          const { outcome, detail } = lidarr?.latest.get(song.file_id) ?? song;
          return (
            <li key={song.file_id} className="flex flex-wrap items-center gap-x-2 px-4 py-2 sm:flex-nowrap">
              <PlayButton song={toPlayable(song)} />
              <div className="min-w-0 flex-1 basis-3/4 sm:basis-0">
                <p className="truncate">
                  {songLabel(song)} <span className="text-muted">· {song.artist}</span>
                </p>
                <p className="truncate text-xs text-muted" title={song.path}>
                  {song.album && `${song.album} · `}
                  {song.source ?? ""}
                </p>
                {lidarr && outcome && (
                  <p className="text-xs text-muted">
                    {OUTCOME_LABEL[outcome] ?? outcome}
                    {detail && `: ${detail}`}
                  </p>
                )}
              </div>
              <div className="ml-auto flex shrink-0 items-center">
                {lidarr && (!outcome || SENDABLE.has(outcome)) && (
                  <Button
                    size="sm"
                    tone="ghost"
                    className="shrink-0"
                    disabled={lidarr.sending}
                    onClick={() => lidarr.onSend(song.file_id)}
                    aria-label={`${SEND_LABEL}: ${songLabel(song)}`}
                  >
                    <Send className="size-4" /> {outcome ? "Try again" : SEND_LABEL}
                  </Button>
                )}
                <Button
                  size="sm"
                  tone="ghost"
                  className="shrink-0"
                  disabled={dismissing}
                  onClick={() => onDismiss(song.file_id)}
                  aria-label={`Dismiss ${songLabel(song)}`}
                  title="Take it off this list"
                >
                  <Check className="size-4" /> Dismiss
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
      {more.isError && (
        <div className="border-t border-line px-4 py-2">
          <Status kind="error">{more.error.message}</Status>
        </div>
      )}
      {group.total > songs.length && (
        <div className="flex flex-col items-center gap-1 border-t border-line px-4 py-2 text-center text-sm text-muted">
          Showing {formatCount(songs.length)} of {formatCount(group.total)}.
          <Button
            size="sm"
            tone="ghost"
            disabled={fetching}
            onClick={() => (wantMore ? void more.fetchNextPage() : setWantMore(true))}
          >
            Show {formatCount(Math.min(REACQUIRE_PAGE, group.total - songs.length))} more
          </Button>
        </div>
      )}
    </Card>
  );
}
