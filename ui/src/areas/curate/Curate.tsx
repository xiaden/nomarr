import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitMerge, PenLine, Scissors, Search, Trash2 } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { AreaPage } from "@/areas/AreaPage";
import { CURATE_HOW, CURATE_INTRO, PENDING } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import type { components } from "@/lib/api-schema";
import { Button } from "@/ui/Button";
import { Card } from "@/ui/Card";
import { Input, Select } from "@/ui/Field";
import { ConfirmButton } from "@/ui/Confirm";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";

import { EditSong } from "./EditSong";
import { Tabs } from "@/ui/Tabs";
import { GenreFixes, SmallValues, SoundHeader } from "./GenreSound";
import { Formats, Reacquire } from "./Formats";

type TagValue = components["schemas"]["TagValueItemResponse"];
const NAMES = ["artist", "album_artist", "album", "genre", "composer", "label", "year"];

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
  const split = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/tag-curation/split", {
          body: { source_tag_id: tag.id, song_ids: [...picked], new_value: value.trim() },
        }),
      ),
    onSuccess: () => {
      void invalidate();
      onDone();
    },
  });
  return (
    <div className="mt-3 rounded-lg bg-raised/50 p-3">
      <ul className="max-h-64 overflow-y-auto text-sm">
        {songs.data?.songs.map((song) => (
          <li key={song.file_id} className="flex items-center gap-1">
            <PlayButton
              song={{
                fileId: song.file_id,
                title: song.title ?? song.path.split("/").pop() ?? "",
                artist: song.artist,
              }}
            />
            <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 py-0.5">
              <input
                type="checkbox"
                className="accent-[var(--accent)]"
                checked={picked.has(song.file_id)}
                onChange={(event) => {
                  const next = new Set(picked);
                  if (event.target.checked) next.add(song.file_id);
                  else next.delete(song.file_id);
                  setPicked(next);
                }}
              />
              <span className="truncate">
                {song.title ?? song.path.split("/").pop()} <span className="text-muted">· {song.artist}</span>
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
          disabled={picked.size === 0 || !value.trim() || split.isPending}
          onClick={() => split.mutate()}
        >
          <Scissors className="size-4" /> Split {picked.size || ""}
        </Button>
      </div>
      {split.isError && <p className="mt-2 text-sm text-alert">{split.error.message}</p>}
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
  return (
    <li className="px-4 py-2">
      <div className="flex items-center gap-3">
        <input
          type="checkbox"
          className="accent-[var(--accent)]"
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
        <span className="text-sm tabular-nums text-faint">{tag.song_count}</span>
        <Button
          size="sm"
          tone="ghost"
          onClick={() => setMode(mode === "rename" ? "none" : "rename")}
          aria-label="Rename"
        >
          <PenLine className="size-4" />
        </Button>
        <ConfirmButton
          title={`Remove “${tag.value}”?`}
          body={`It comes off all ${tag.song_count} song${tag.song_count === 1 ? "" : "s"}; their other ${tag.name.replace("_", " ")} values stay.`}
          confirmLabel="Remove"
          onConfirm={() => remove.mutate()}
          disabled={remove.isPending}
        >
          <Trash2 className="size-4" />
        </ConfirmButton>
      </div>
      {remove.isError && <p className="pl-7 text-sm text-alert">{remove.error.message}</p>}
      {mode === "rename" && (
        <div className="mt-2 flex gap-2 pl-7">
          <Input className="h-8" value={value} onChange={(event) => setValue(event.target.value)} />
          <Button
            size="sm"
            tone="primary"
            disabled={!value.trim() || value === tag.value || rename.isPending}
            onClick={() => rename.mutate()}
          >
            Rename
          </Button>
        </div>
      )}
      {rename.isError && <p className="pl-7 text-sm text-alert">{rename.error.message}</p>}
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
  const [selected, setSelected] = useState<Map<string, TagValue>>(new Map());
  const [canonical, setCanonical] = useState("");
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
  const merge = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/tag-curation/merge", {
          body: { canonical_tag_id: canonical, source_tag_ids: [...selected.keys()].filter((id) => id !== canonical) },
        }),
      ),
    onSuccess: () => {
      setSelected(new Map());
      void invalidate();
    },
  });
  return (
    <>
      <Card>
        <p className="text-sm text-muted">Every value of one tag, most used first.</p>
        <Explain id="curate.how" title="Rename, merge, split, remove">
          {CURATE_HOW}
        </Explain>
      </Card>
      <Card className="p-0">
        <div className="flex flex-wrap gap-2 border-b border-line p-4">
          <Select
            className="w-44"
            value={name}
            onChange={(event) => {
              setName(event.target.value);
              setSelected(new Map());
            }}
          >
            {NAMES.map((tagName) => (
              <option key={tagName} value={tagName}>
                {tagName.replace("_", " ")}
              </option>
            ))}
          </Select>
          <label className="flex flex-1 items-center gap-2 rounded-lg border border-line bg-bg px-3 focus-within:border-accent">
            <Search className="size-4 text-faint" />
            <input
              value={prefix}
              onChange={(event) => setPrefix(event.target.value)}
              placeholder="Search values…"
              className="h-10 w-full bg-transparent outline-none"
            />
          </label>
        </div>
        {selected.size > 1 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-line bg-raised/40 px-4 py-3 text-sm">
            Merge {selected.size} values into
            <Select className="h-8 w-56" value={canonical} onChange={(event) => setCanonical(event.target.value)}>
              <option value="">choose one…</option>
              {[...selected.values()].map((tag) => (
                <option key={tag.id} value={tag.id}>
                  {tag.value}
                </option>
              ))}
            </Select>
            <Button size="sm" tone="primary" disabled={!canonical || merge.isPending} onClick={() => merge.mutate()}>
              <GitMerge className="size-4" /> Merge
            </Button>
            {merge.isError && <span className="text-alert">{merge.error.message}</span>}
          </div>
        )}
        <ul className="divide-y divide-line">
          {values.data?.tags.map((tag) => (
            <ValueRow
              key={tag.id}
              tag={tag}
              selected={selected.has(tag.id)}
              onSelect={(on) => {
                const next = new Map(selected);
                if (on) next.set(tag.id, tag);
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
          <p className="border-t border-line px-4 py-2 text-center text-xs text-faint">
            Showing {values.data.tags.length} of {values.data.total.toLocaleString()} — narrow it with a search.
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

  return (
    <AreaPage title="Curate" blurb="Tidy the tags your music came with">
      <Card>
        <p className="text-sm text-muted">{CURATE_INTRO}</p>
      </Card>
      {count > 0 && (
        <Card className="flex flex-wrap items-center justify-between gap-3">
          <span>
            {count.toLocaleString()} file{count === 1 ? "" : "s"} have edits not yet written into the file.
          </span>
          <Button tone="primary" disabled={commit.isPending} onClick={() => commit.mutate("none")}>
            Write them now
          </Button>
          {changed > 0 && (
            <div className="flex w-full flex-col gap-2 rounded-lg bg-raised/50 p-3 text-sm">
              <span>
                {changed.toLocaleString()} of them were changed by another app (a tag editor, Lidarr retagging) after
                Nomarr read them, so Nomarr left them alone. Which tags should win?
              </span>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" tone="primary" disabled={commit.isPending} onClick={() => commit.mutate("files")}>
                  Write Nomarr&rsquo;s tags over them
                </Button>
                <ConfirmButton
                  title="Keep the files' tags?"
                  body={`Nomarr takes the tags those ${changed.toLocaleString()} files have now. Edits you made to those songs here and haven't written yet are lost.`}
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
                <SoundHeader />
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
          { value: "values", label: "All values", content: <AllValues /> },
          { value: "song", label: "Edit one song", content: <EditSong /> },
          { value: "formats", label: "Formats", content: <Formats /> },
          { value: "reacquire", label: "Re-acquire", content: <Reacquire /> },
        ]}
      />
    </AreaPage>
  );
}
