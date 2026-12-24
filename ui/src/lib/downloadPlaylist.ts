import { useMutation } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import { download } from "./playlists";

/** Most songs one playlist file takes (nomarr/interfaces/api/types/navidrome_types.py: the static route's `file_ids`). */
export const PLAYLIST_FILE_MAX = 200;

/** The songs that go into one file, and how many of the list were left off because a file holds at most 200. */
export function fileIdsForPlaylist(fileIds: readonly string[]): { sent: string[]; cut: number } {
  const sent = fileIds.slice(0, PLAYLIST_FILE_MAX);
  return { sent, cut: fileIds.length - sent.length };
}

/** After a download: how many songs went into the file against how many were sent, when some were left out. */
export function leftOutNote(trackCount: number, sent: number): string | undefined {
  return trackCount < sent ? `${trackCount} of ${sent} songs are in the file; the rest were left out.` : undefined;
}

/** Save a list of songs as an M3U file in the browser (the static-playlist route builds the file). Nothing goes to Navidrome. */
export function useDownloadPlaylist() {
  return useMutation({
    mutationFn: async ({ name, fileIds }: { name: string; fileIds: readonly string[] }) => {
      const { sent } = fileIdsForPlaylist(fileIds);
      const result = unwrap(
        await api.POST("/api/web/navidrome/playlist/static", { body: { file_ids: sent, playlist_name: name } }),
      );
      download(`${name}.m3u`, result.m3u_content, "audio/x-mpegurl");
      return { trackCount: result.track_count, sent: sent.length, savedPath: result.saved_path ?? null };
    },
  });
}
