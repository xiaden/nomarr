import { useQuery } from "@tanstack/react-query";
import { Status } from "@/ui/Status";
import { useDeferredValue, useState } from "react";

import { INSPECT_HOW } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import { songLabel, toPlayable, useSongSearch } from "@/lib/songs";
import { Card, CardTitle } from "@/ui/Card";
import { Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { SearchField } from "@/ui/SearchField";

function FileTags({ fileId }: { fileId: string }) {
  const tags = useQuery({
    queryKey: ["research", "file-tags", fileId],
    queryFn: async () =>
      unwrap(await api.GET("/api/web/library/file/{file_id}/tag", { params: { path: { file_id: fileId } } })),
  });
  if (!tags.data) return null;
  const sorted = [...tags.data.tags].sort(
    (a, b) => Number(a.is_nomarr) - Number(b.is_nomarr) || a.key.localeCompare(b.key),
  );
  return (
    <Card>
      <CardTitle aside={<PlayButton song={{ fileId, title: tags.data.path.split("/").pop() ?? "" }} />}>
        {tags.data.path.split("/").pop()}
      </CardTitle>
      <p className="-mt-2 mb-3 break-all text-xs text-muted">{tags.data.path}</p>
      <table className="w-full text-sm">
        <tbody className="divide-y divide-line">
          {sorted.map((tag, index) => (
            <tr key={`${tag.key}-${index}`}>
              <td className={`py-1.5 pr-4 align-top font-mono text-xs ${tag.is_nomarr ? "text-accent" : "text-muted"}`}>
                {tag.key}
              </td>
              <td className="break-all">{tag.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function InspectTab() {
  const [text, setText] = useState("");
  const deferred = useDeferredValue(text);
  const [fileId, setFileId] = useState<string>();
  const songs = useSongSearch(deferred, 0);
  return (
    <div className="flex flex-col gap-5">
      <Card>
        <SearchField
          label="Find a song to inspect"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Find a song…"
        />
        <Explain id="research.inspect" title="What you're seeing">
          {INSPECT_HOW}
        </Explain>
        {songs.isError && <Status kind="error">{songs.error.message}</Status>}
        {deferred && (
          <ul className="mt-3 max-h-64 overflow-y-auto text-sm">
            {songs.data?.files.map((song) => (
              <li key={song.file_id} className="flex items-center gap-1">
                <PlayButton song={toPlayable(song)} />
                <button
                  type="button"
                  onClick={() => setFileId(song.file_id)}
                  className={`w-full truncate rounded px-2 py-1 text-left hover:bg-raised ${song.file_id === fileId ? "text-accent" : ""}`}
                >
                  {songLabel(song)} <span className="text-muted">· {song.artist}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
      {fileId && <FileTags fileId={fileId} />}
    </div>
  );
}
