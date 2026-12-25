import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitMerge, PenLine, Scissors, Trash2 } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { AreaPage } from "@/areas/AreaPage";
import { NO_MUSIC_YET } from "@/copy/areas";
import { CURATE_HOW, CURATE_INTRO, GENRES_INTRO, PENDING } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button, IconButton } from "@/ui/Button";
import { Card } from "@/ui/Card";
import { Input, Select } from "@/ui/Field";
import { ConfirmButton } from "@/ui/Confirm";
import { Explain } from "@/ui/Layers";
import { NoMusicYet, useNoMusicYet } from "@/ui/NoMusicYet";
import { PlayButton } from "@/ui/PlayButton";

import { EditSong } from "./EditSong";
import { UndoProvider, useUndo } from "./undo";
import { Tabs } from "@/ui/Tabs";
import { GenreFixes, SmallValues, SoundHeader } from "./GenreSound";
import { Duplicates } from "./Duplicates";
import { Seasonal } from "./Seasonal";
import { Formats } from "./Formats";
import { Reacquire } from "./Reacquire";
import { songLabel, toPlayable } from "@/lib/songs";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";
import { SearchField } from "@/ui/SearchField";
import { Checkbox } from "@/ui/Checkbox";

type TagValue = components["schemas"]["TagValueItemResponse"];
/** The tags a tag write puts into the files; an edit to any other would never get there. */
const NAMES = ["artist", "album", "genre"];

function useInvalidate() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: ["curate"] });
}

function SongsOf({ tag, onDone }: { tag: TagValue; onDone: () => void }) {
  const songs = useQuery({
    queryKey: ["curate", "songs", tag.id],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/tag-curation/{tag_id}/song", {
          params: { path: { tag_id: tag.id }, query: { limit: 500 } },
        }),
      ),
  });
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [value, setValue] = useState("");
  const invalidate = useInvalidate();
  const undo = useUndo();
  const split = useMutation({
    mutationFn: async (body: { song_ids: string[]; new_value: string }) =>
      unwrap(await api.POST("/api/web/tag-curation/split", { body: { source_tag_id: tag.id, ...body } })),
    onSuccess: () => void invalidate(),
  });
  const startSplit = () => {
    const body = { song_ids: [...picked], new_value: value.trim() };
    undo.schedule(
      `split:${tag.id}:${Date.now()}`,
      `Moved ${formatCount(body.song_ids.length)} song${body.song_ids.length === 1 ? "" : "s"} to “${body.new_value}”`,
      () => split.mutateAsync(body),
    );
    onDone();
  };
  return (
    <div className="mt-3 rounded-lg bg-raised p-3">
      <ul className="max-h-64 overflow-y-auto text-sm">
        {songs.data?.songs.map((song) => (
          <li key={song.file_id} className="flex items-center gap-1">
            <PlayButton song={toPlayable(song)} />
            <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-0.5">
              <Checkbox
                label={`Move ${songLabel(song)} to the new value`}
                hideLabel
                className="min-h-0 py-0"
                checked={picked.has(song.file_id)}
                onChange={(event) => {
                  const next = new Set(picked);
                  if (event.target.checked) next.add(song.file_id);
                  else next.delete(song.file_id);
                  setPicked(next);
                }}
              />
              <span className="truncate">
                {songLabel(song)} <span className="text-muted">· {song.artist}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex flex-wrap gap-2">
        <Input
          className="h-8 max-w-xs"
          placeholder="New value for the ticked songs"
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
        <Button
          size="sm"
          tone="action"
          disabled={picked.size === 0 || !value.trim() || split.isPending}
          onClick={startSplit}
        >
          <Scissors className="size-4" /> Split {picked.size ? formatCount(picked.size) : ""}
        </Button>
      </div>
      {split.isError && (
        <Status kind="error" className="mt-2">
          {split.error.message}
        </Status>
      )}
    </div>
  );
}

function ValueRow({
  tag,
  selected,
  onSelect,
}: {
  tag: TagValue;
  selected: boolean;
  onSelect: (selected: boolean) => void;
}) {
  const [mode, setMode] = useState<"none" | "rename" | "songs">("none");
  const [value, setValue] = useState(tag.value);
  const invalidate = useInvalidate();
  const undo = useUndo();
  const remove = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/tag-curation/remove", { body: { tag_id: tag.id } })),
    onSuccess: () => void invalidate(),
  });
  const rename = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST("/api/web/tag-curation/rename", { body: { tag_id: tag.id, new_value: value.trim() } })),
    onSuccess: () => {
      setMode("none");
      void invalidate();
    },
  });
  if (undo.isGone(`value:${tag.id}`)) return null;
  return (
    <li className="px-4 py-2">
      <div className="flex items-center gap-3">
        <Checkbox
          label={`Select ${tag.value}`}
          hideLabel
          className="min-h-0 py-0"
          checked={selected}
          onChange={(event) => onSelect(event.target.checked)}
        />
        <button
          type="button"
          className="min-w-0 flex-1 truncate text-left hover:text-accent"
          onClick={() => setMode(mode === "songs" ? "none" : "songs")}
        >
          {tag.value}
        </button>
        <span className="text-sm tabular-nums text-muted">{formatCount(tag.song_count)}</span>
        <IconButton label={`Rename ${tag.value}`} onClick={() => setMode(mode === "rename" ? "none" : "rename")}>
          <PenLine className="size-4" />
        </IconButton>
        <IconButton
          label={`Remove ${tag.value} from every song`}
          tone="ghostDanger"
          disabled={remove.isPending}
          onClick={() =>
            undo.schedule(
              `value:${tag.id}`,
              `Removed “${tag.value}” from ${formatCount(tag.song_count)} song${tag.song_count === 1 ? "" : "s"}`,
              () => remove.mutateAsync(),
            )
          }
        >
          <Trash2 className="size-4" />
        </IconButton>
      </div>
      {remove.isError && (
        <Status kind="error" className="pl-7">
          {remove.error.message}
        </Status>
      )}
      {mode === "rename" && (
        <div className="mt-2 flex gap-2 pl-7">
          <Input className="h-8" value={value} onChange={(event) => setValue(event.target.value)} />
          <Button
            size="sm"
            tone="action"
            disabled={!value.trim() || value === tag.value || rename.isPending}
            onClick={() => rename.mutate()}
          >
            Rename
          </Button>
        </div>
      )}
      {rename.isError && (
        <Status kind="error" className="pl-7">
          {rename.error.message}
        </Status>
      )}
      {mode === "songs" && (
        <div className="pl-7">
          <SongsOf tag={tag} onDone={() => setMode("none")} />
        </div>
      )}
    </li>
  );
}

/** Every value of one tag, with rename, merge, split and remove. */
function AllValues() {
  const [name, setName] = useState("artist");
  const [prefix, setPrefix] = useState("");
  const deferred = useDeferredValue(prefix);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [pickedCanonical, setCanonical] = useState("");
  const invalidate = useInvalidate();
  const values = useQuery({
    queryKey: ["curate", "values", name, deferred],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/web/tag-curation/value", {
          params: { query: { name, prefix: deferred || undefined, limit: 200 } },
        }),
      ),
  });
  const undo = useUndo();
  const merge = useMutation({
    mutationFn: async (body: { canonical_tag_id: string; source_tag_ids: string[] }) =>
      unwrap(await api.POST("/api/web/tag-curation/merge", { body })),
    onSuccess: () => void invalidate(),
  });
  // Only values still on screen count: a removed, renamed or searched-away row is not part of the merge.
  const chosen = (values.data?.tags ?? []).filter((tag) => selected.has(tag.id) && !undo.isGone(`value:${tag.id}`));
  const canonicalTag = chosen.find((tag) => tag.id === pickedCanonical);
  const canonical = canonicalTag?.id ?? "";
  const startMerge = () => {
    const sources = chosen.map((tag) => tag.id).filter((id) => id !== canonical);
    const into = canonicalTag?.value ?? "";
    undo.schedule(
      sources.map((id) => `value:${id}`),
      `Merged ${formatCount(sources.length)} value${sources.length === 1 ? "" : "s"} into “${into}”`,
      () => merge.mutateAsync({ canonical_tag_id: canonical, source_tag_ids: sources }),
    );
    setSelected(new Set());
    setCanonical("");
  };
  return (
    <>
      <Explain id="curate.how" title="Every value of one tag, most used first: rename, merge, split, remove">
        {CURATE_HOW}
      </Explain>
      <Card className="p-0">
        <div className="sticky top-16 z-10 flex flex-wrap gap-2 rounded-t-card border-b border-line bg-surface p-4">
          <Select
            className="w-44"
            aria-label="Tag"
            value={name}
            onChange={(event) => {
              setName(event.target.value);
              setSelected(new Set());
              setCanonical("");
            }}
          >
            {NAMES.map((tagName) => (
              <option key={tagName} value={tagName}>
                {tagName.replace("_", " ")}
              </option>
            ))}
          </Select>
          <SearchField
            className="flex-1"
            label="Search values"
            value={prefix}
            onChange={(event) => setPrefix(event.target.value)}
            placeholder="Search values…"
          />
        </div>
        {chosen.length > 1 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-line bg-raised px-4 py-3 text-sm">
            Merge {chosen.length} values into
            <Select className="h-8 w-56" value={canonical} onChange={(event) => setCanonical(event.target.value)}>
              <option value="">choose one…</option>
              {chosen.map((tag) => (
                <option key={tag.id} value={tag.id}>
                  {tag.value}
                </option>
              ))}
            </Select>
            <Button size="sm" tone="action" disabled={!canonical || merge.isPending} onClick={startMerge}>
              <GitMerge className="size-4" /> Merge
            </Button>
          </div>
        )}
        <ul className="divide-y divide-line">
          {values.data?.tags.map((tag) => (
            <ValueRow
              key={tag.id}
              tag={tag}
              selected={selected.has(tag.id)}
              onSelect={(on) => {
                const next = new Set(selected);
                if (on) next.add(tag.id);
                else next.delete(tag.id);
                setSelected(next);
              }}
            />
          ))}
          {values.isSuccess && values.data.tags.length === 0 && (
            <li className="px-4 py-6 text-center text-muted">No values.</li>
          )}
        </ul>
        {values.data && values.data.total > values.data.tags.length && (
          <p className="border-t border-line px-4 py-2 text-center text-xs text-muted">
            Showing {formatCount(values.data.tags.length)} of {formatCount(values.data.total)} — narrow it with a
            search.
          </p>
        )}
      </Card>
    </>
  );
}

export function Curate() {
  const invalidate = useInvalidate();
  const pending = useQuery({
    queryKey: ["curate", "pending"],
    queryFn: async () => unwrap(await api.GET("/api/web/tag-curation/pending-count")),
  });
  const commit = useMutation({
    mutationFn: async (overwrite: "none" | "files" | "database") =>
      unwrap(await api.POST("/api/web/tag-curation/commit", { body: { overwrite } })),
    onSuccess: () => void invalidate(),
  });
  const count = pending.data?.count ?? 0;
  const changed = pending.data?.changed_on_disk ?? 0;
  if (useNoMusicYet())
    return (
      <AreaPage area="curate" wide>
        <NoMusicYet>{NO_MUSIC_YET.curate}</NoMusicYet>
      </AreaPage>
    );

  return (
    <AreaPage area="curate" wide>
      <UndoProvider>
        <div className="-mb-2 -mt-3">
          <Explain id="curate.intro" title="What Curate does">
            {CURATE_INTRO}
          </Explain>
        </div>
        {pending.isError && <Status kind="error">{pending.error.message}</Status>}
        {count > 0 && (
          <Card className="flex flex-wrap items-center justify-between gap-3 py-3">
            <span>
              {formatCount(count)} file{count === 1 ? "" : "s"} have edits not yet written into the file.
            </span>
            <Button size="sm" tone="primary" disabled={commit.isPending} onClick={() => commit.mutate("none")}>
              Write them now
            </Button>
            {commit.isError && (
              <Status kind="error" className="w-full">
                {commit.error.message}
              </Status>
            )}
            {changed > 0 && (
              <div className="flex w-full flex-col gap-2 rounded-lg bg-raised p-3 text-sm">
                <span>
                  {formatCount(changed)} of them were changed by another app (a tag editor, Lidarr retagging) after
                  Nomarr read them, so Nomarr left them alone. Which tags should win?
                </span>
                <div className="flex flex-wrap gap-2">
                  <ConfirmButton
                    title="Write Nomarr's tags over them?"
                    body={`The tags those ${formatCount(changed)} files have now are replaced by Nomarr's. Nomarr can't bring the other app's tags back.`}
                    confirmLabel="Write Nomarr's tags"
                    tone="danger"
                    disabled={commit.isPending}
                    onConfirm={() => commit.mutate("files")}
                  >
                    Write Nomarr&rsquo;s tags over them
                  </ConfirmButton>
                  <ConfirmButton
                    title="Keep the files' tags?"
                    body={`Nomarr takes the tags those ${formatCount(changed)} files have now. Edits you made to those songs here and haven't written yet are lost.`}
                    confirmLabel="Keep the files' tags"
                    tone="quiet"
                    disabled={commit.isPending}
                    onConfirm={() => commit.mutate("database")}
                  >
                    Keep the files&rsquo; tags
                  </ConfirmButton>
                </div>
              </div>
            )}
            <div className="w-full">
              <Explain id="curate.pending" title="Why write?">
                {PENDING}
              </Explain>
            </div>
          </Card>
        )}
        <Tabs
          tabs={[
            {
              value: "genres",
              label: "Genres",
              content: (
                <>
                  <SoundHeader usage={GENRES_INTRO} />
                  <GenreFixes />
                </>
              ),
            },
            {
              value: "small",
              label: "Small genres",
              content: (
                <>
                  <SoundHeader />
                  <SmallValues />
                </>
              ),
            },
            { value: "seasonal", label: "Seasonal", content: <Seasonal /> },
            { value: "values", label: "All values", content: <AllValues /> },
            { value: "song", label: "Edit one song", content: <EditSong /> },
            { value: "formats", label: "Formats", content: <Formats /> },
            { value: "duplicates", label: "Duplicates", content: <Duplicates /> },
            { value: "reacquire", label: "Re-acquire", content: <Reacquire /> },
          ]}
        />
      </UndoProvider>
    </AreaPage>
  );
}
