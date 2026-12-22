import { useMutation } from "@tanstack/react-query";
import { Download, Link2 } from "lucide-react";
import { useState } from "react";

import { IMPORT_INTRO, IMPORT_MATCHES } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import { useLibraries } from "@/lib/libraries";
import { download } from "@/lib/playlists";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { ProgressBar } from "@/ui/Progress";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";
import { SearchField } from "@/ui/SearchField";

export function ImportPlaylist() {
  const libraries = useLibraries();
  const [url, setUrl] = useState("");
  const [library, setLibrary] = useState("");
  const convert = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.POST("/api/web/playlist-import/convert", {
          body: { playlist_url: url.trim(), library_id: library || null },
        }),
      ),
  });
  const result = convert.data;
  const unmatched = result?.unmatched_tracks ?? [];
  const matches = result?.all_matches ?? [];

  return (
    <>
      <Card>
        <CardTitle>Bring in a playlist</CardTitle>
        <p className="mb-4 text-sm text-muted">{IMPORT_INTRO}</p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <SearchField
            className="flex-1"
            icon={Link2}
            label="Playlist link"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
            placeholder="https://open.spotify.com/playlist/… or https://www.deezer.com/playlist/…"
          />
          <Button
            tone={result ? "quiet" : "primary"}
            disabled={!url.trim() || convert.isPending}
            onClick={() => convert.mutate()}
          >
            {convert.isPending ? "Matching…" : "Match tracks"}
          </Button>
        </div>
        <Advanced id="playlists.import-library" title="Search one library only">
          <Select value={library} onChange={(event) => setLibrary(event.target.value)}>
            <option value="">All libraries</option>
            {libraries.data?.map((lib) => (
              <option key={lib.library_uuid} value={lib.library_id}>
                {lib.name}
              </option>
            ))}
          </Select>
        </Advanced>
        {convert.isError && (
          <Status kind="error" className="mt-2">
            {convert.error.message}
          </Status>
        )}
      </Card>

      {result && (
        <Card>
          <CardTitle aside={<span className="text-sm text-muted">{result.playlist_metadata.source_platform}</span>}>
            {result.playlist_metadata.name}
          </CardTitle>
          <p className="mb-2 text-lg">
            {result.matched_count} of {result.total_tracks} tracks found in your library
          </p>
          <ProgressBar done={result.matched_count} total={result.total_tracks} />
          <p className="mt-2 text-sm text-muted">
            {result.exact_matches} exact · {result.fuzzy_matches} fuzzy · {result.ambiguous_count} ambiguous ·{" "}
            {result.not_found_count} not found
          </p>
          <Explain id="playlists.import-matches" title="What do these mean?">
            {IMPORT_MATCHES}
          </Explain>
          <Button
            className="mt-4"
            tone="primary"
            disabled={result.matched_count === 0}
            onClick={() => download(`${result.playlist_metadata.name}.m3u`, result.m3u_content, "audio/x-mpegurl")}
          >
            <Download className="size-4" /> Download .m3u
          </Button>
          {unmatched.length > 0 && (
            <details className="mt-4 text-sm">
              <summary className="cursor-pointer text-muted">Not in your library ({unmatched.length})</summary>
              <ul className="mt-2 flex flex-col gap-1">
                {unmatched.map((track) => (
                  <li key={track.position} className="text-muted">
                    {track.title} · {track.artist}
                  </li>
                ))}
              </ul>
            </details>
          )}
          <Advanced id="playlists.import-detail" title="Every match">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-muted">
                  <th scope="col" className="py-1 pr-2 font-medium">
                    Result
                  </th>
                  <th scope="col" className="pr-2 font-medium">
                    Track in the playlist
                  </th>
                  <th scope="col" className="font-medium">
                    Song in your library
                  </th>
                  <th scope="col" className="pl-2 text-right font-medium">
                    Match score
                  </th>
                </tr>
              </thead>
              <tbody>
                {matches.map((match) => (
                  <tr key={match.input_track.position} className="align-top">
                    <td className="py-0.5 pr-2 text-muted">{match.status}</td>
                    <td className="pr-2">
                      {match.input_track.title} · {match.input_track.artist}
                    </td>
                    <td className="text-muted">
                      {match.matched_file ? (
                        <span className="flex items-center gap-1">
                          <PlayButton
                            song={{
                              fileId: match.matched_file.file_id,
                              title: match.matched_file.title || match.matched_file.path,
                              artist: match.matched_file.artist,
                            }}
                          />
                          <span className="break-all">{match.matched_file.path}</span>
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="pl-2 text-right tabular-nums text-muted">{match.confidence.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Advanced>
        </Card>
      )}
    </>
  );
}
