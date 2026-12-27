import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useDeferredValue, useMemo, useState } from "react";

import { EDIT_SONG } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import { withoutSaved } from "@/lib/drafts";
import { songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";
import { SearchField } from "@/ui/SearchField";

/** The tags a tag write puts into the files, in the order shown; an edit to any other would never get there. */
const EDITABLE = ["title", "artist", "artists", "album", "genre"];

/** Tags that hold one value: a ";" inside one is part of the text, not a separator. */
const SINGLE_VALUED = ["title", "artist", "album"];

/**
 * The values a field's text stands for. Several values are shown joined by "; ", so
 * the text splits there, except for tags that hold one value, and for a field
 * whose one existing value already contains ";" (it is not several values).
 */
export function fieldValues(key: string, text: string, original: string[]): string[] {
  const oneValueWithSemicolon = original.length === 1 && original[0].includes(";");
  if (SINGLE_VALUED.includes(key) || oneValueWithSemicolon) return text.trim() ? [text.trim()] : [];
  return text
    .split(";")
    .map((value) => value.trim())
    .filter(Boolean);
}

function TagEditor({ fileId }: { fileId: string }) {
  const queryClient = useQueryClient();
  const tags = useQuery({
    queryKey: ["curate", "file", fileId],
    queryFn: async () =>
      unwrap(await api.GET("/api/web/library/file/{file_id}/tag", { params: { path: { file_id: fileId } } })),
  });
  const current = useMemo(() => {
    const byKey = new Map<string, string[]>();
    for (const tag of tags.data?.tags ?? []) {
      if (tag.is_nomarr || !EDITABLE.includes(tag.key)) continue;
      byKey.set(tag.key, [...(byKey.get(tag.key) ?? []), tag.value]);
    }
    // "artists" is shown only for a file that has it: a write fills it in from the artist.
    return EDITABLE.filter((key) => key !== "artists" || byKey.has(key)).map((key): [string, string[]] => [
      key,
      byKey.get(key) ?? [],
    ]);
  }, [tags.data]);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: async ({ edits, saved }: { edits: [string, string][]; saved: [string, string][] }) => {
      for (const [name, text] of edits) {
        const values = fieldValues(name, text, current.find(([key]) => key === name)?.[1] ?? []);
        // With both artist fields typed, each is stored as typed instead of following the other.
        const keep_other = ["artist", "artists"].every((field) => edits.some(([edited]) => edited === field));
        unwrap(
          await api.PATCH("/api/web/tag-curation/file/{file_id}/tag", {
            params: { path: { file_id: fileId } },
            body: { name, values, keep_other },
          }),
        );
        saved.push([name, text]);
      }
    },
    // Also after a failure: the fields saved before it are done. The new tags are read before the
    // edits are dropped, so a field never shows its old value.
    onSettled: async (_data, _error, { saved }) => {
      await queryClient.invalidateQueries({ queryKey: ["curate"] });
      setDraft((current) => saved.reduce((left, [name, text]) => withoutSaved(left, name, text), current));
    },
  });
  if (tags.isPending) return <Status kind="loading">Loading the tags…</Status>;
  if (!tags.data) return <Status kind="error">{tags.error?.message ?? "The tags could not be loaded."}</Status>;
  return (
    <div className="mt-4">
      <p className="mb-2 flex items-center gap-1 break-all text-xs text-muted">
        <PlayButton song={{ fileId, title: tags.data.path.split("/").pop() ?? "" }} />
        {tags.data.path}
      </p>
      <div className="grid gap-2">
        {current.map(([key, values]) => (
          <label key={key} className="grid items-center gap-1 sm:grid-cols-[10rem_1fr] sm:gap-3">
            <span className="text-sm text-muted">{key}</span>
            <Input
              className="h-9"
              value={draft[key] ?? values.join("; ")}
              onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
            />
          </label>
        ))}
      </div>
      {Object.keys(draft).length > 0 && (
        <div className="mt-3 flex gap-2">
          <Button
            tone="primary"
            size="sm"
            disabled={save.isPending}
            onClick={() => save.mutate({ edits: Object.entries(draft), saved: [] })}
          >
            Save
          </Button>
          <Button tone="ghost" size="sm" onClick={() => setDraft({})}>
            Discard
          </Button>
        </div>
      )}
      {save.isError && (
        <Status kind="error" className="mt-2">
          {save.error.message}
        </Status>
      )}
    </div>
  );
}

export function EditSong() {
  const [text, setText] = useState("");
  const deferred = useDeferredValue(text);
  const [fileId, setFileId] = useState<string>();
  const songs = useSongSearch(deferred, 0);
  return (
    <Card>
      <CardTitle>Edit one song</CardTitle>
      <SearchField
        label="Find a song to edit"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Find a song…"
      />
      <Explain id="curate.edit-song" title="How editing works">
        {EDIT_SONG}
      </Explain>
      {songs.isError && <Status kind="error">{songs.error.message}</Status>}
      {deferred && !fileId && (
        <ul className="mt-2 max-h-56 overflow-y-auto text-sm">
          {songs.data?.files.map((song) => (
            <li key={song.file_id} className="flex items-center gap-1">
              <PlayButton song={toPlayable(song)} />
              <button
                type="button"
                onClick={() => setFileId(song.file_id)}
                className="w-full truncate rounded px-2 py-1 text-left hover:bg-raised"
              >
                {songLabel(song)} <span className="text-muted">· {song.artist}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {fileId && (
        <>
          <Button size="sm" tone="ghost" className="mt-2" onClick={() => setFileId(undefined)}>
            ← Pick another song
          </Button>
          <TagEditor key={fileId} fileId={fileId} />
        </>
      )}
    </Card>
  );
}
