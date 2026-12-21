import { useQuery } from "@tanstack/react-query";
import { ChevronRight, CornerLeftUp, Folder } from "lucide-react";

import { api, unwrap } from "@/lib/api";

/** Browse folders under the configured music root. `value` is relative to that root ("" = the root). */
export function FolderPicker({ value, onChange }: { value: string; onChange: (path: string) => void }) {
  const listing = useQuery({
    queryKey: ["fs", value],
    queryFn: async () =>
      unwrap(await api.GET("/api/web/file-system/list", { params: { query: { path: value } } })) as {
        path: string;
        entries: { name: string; is_dir: boolean }[];
      },
  });
  const folders = listing.data?.entries.filter((entry) => entry.is_dir) ?? [];
  const parent = value.includes("/") ? value.slice(0, value.lastIndexOf("/")) : "";

  return (
    <div className="rounded-lg border border-line">
      <div className="flex items-center gap-2 border-b border-line px-3 py-2 text-sm">
        <Folder className="size-4 text-accent" />
        <span className="truncate">{value ? `music/${value}` : "music (the whole music folder)"}</span>
      </div>
      <ul className="max-h-56 overflow-y-auto py-1 text-sm">
        {value && (
          <li>
            <button
              type="button"
              className="flex w-full items-center gap-2 px-3 py-1.5 text-muted hover:bg-raised"
              onClick={() => onChange(parent)}
            >
              <CornerLeftUp className="size-4" /> Up
            </button>
          </li>
        )}
        {listing.isLoading && <li className="px-3 py-1.5 text-faint">Loading…</li>}
        {listing.isError && <li className="px-3 py-1.5 text-alert">{listing.error.message}</li>}
        {folders.map((folder) => (
          <li key={folder.name}>
            <button
              type="button"
              className="flex w-full items-center justify-between gap-2 px-3 py-1.5 hover:bg-raised"
              onClick={() => onChange(value ? `${value}/${folder.name}` : folder.name)}
            >
              <span className="truncate">{folder.name}</span>
              <ChevronRight className="size-4 text-faint" />
            </button>
          </li>
        ))}
        {listing.isSuccess && folders.length === 0 && <li className="px-3 py-1.5 text-faint">No sub-folders</li>}
      </ul>
    </div>
  );
}
