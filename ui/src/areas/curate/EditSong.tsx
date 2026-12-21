import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";

import { EDIT_SONG } from "@/copy/curate";
import { api, unwrap } from "@/lib/api";
import { useSongSearch } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";

const COMMON = ["title", "artist", "album_artist", "album", "genre", "year", "composer", "label"];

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
      if (tag.is_nomarr || tag.key.startsWith("nom:")) continue;
      byKey.set(tag.key, [...(byKey.get(tag.key) ?? []), tag.value]);
    }
    for (const key of COMMON) if (!byKey.has(key)) byKey.set(key, []);
    return [...byKey.entries()].sort(
      ([a], [b]) => (COMMON.indexOf(a) + 1 || 99) - (COMMON.indexOf(b) + 1 || 99) || a.localeCompare(b),
    );
  }, [tags.data]);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: async () => {
      for (const [name, text] of Object.entries(draft)) {
        const values = text
          .split(";")
          .map((value) => value.trim())
          .filter(Boolean);
        unwrap(
          await api.PATCH("/api/web/tag-curation/file/{file_id}/tag", {
            params: { path: { file_id: fileId } },
            body: { name, values },
          }),
        );
      }
    },
    onSuccess: () => {
      setDraft({});
      void queryClient.invalidateQueries({ queryKey: ["curate"] });
    },
  });
  if (!tags.data) return null;
  return (
    <div className="mt-4">
      <p className="mb-2 flex items-center gap-1 break-all text-xs text-faint">
        <PlayButton song={{ fileId, title: tags.data.path.split("/").pop() ?? "" }} />
        {tags.data.path}
      </p>
      <div className="grid gap-2">
        {current.map(([key, values]) => (
          <label key={key} className="grid items-center gap-1 sm:grid-cols-[10rem_1fr] sm:gap-3">
            <span className="text-sm text-muted">{key.replace("_", " ")}</span>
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
          <Button tone="primary" size="sm" disabled={save.isPending} onClick={() => save.mutate()}>
            Save
          </Button>
          <Button tone="ghost" size="sm" onClick={() => setDraft({})}>
            Discard
          </Button>
        </div>
      )}
      {save.isError && <p className="mt-2 text-sm text-alert">{save.error.message}</p>}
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
      <label className="flex items-center gap-2 rounded-lg border border-line bg-bg px-3 focus-within:border-accent">
        <Search className="size-4 text-faint" />
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Find a song…"
          className="h-10 w-full bg-transparent outline-none"
        />
      </label>
      <Explain id="curate.edit-song" title="How editing works">
        {EDIT_SONG}
      </Explain>
      {deferred && !fileId && (
        <ul className="mt-2 max-h-56 overflow-y-auto text-sm">
          {songs.data?.files.map((song) => (
            <li key={song.file_id} className="flex items-center gap-1">
              <PlayButton
                song={{
                  fileId: song.file_id,
                  title: song.title ?? song.path.split("/").pop() ?? "",
                  artist: song.artist,
                }}
              />
              <button
                type="button"
                onClick={() => setFileId(song.file_id)}
                className="w-full truncate rounded px-2 py-1 text-left hover:bg-raised"
              >
                {song.title ?? song.path.split("/").pop()} <span className="text-faint">· {song.artist}</span>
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
