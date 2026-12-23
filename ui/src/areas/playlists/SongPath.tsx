import { useState } from "react";

import { SONG_MIX_BACKBONE, SONG_PATH_ADVANCED, SONG_PATH_HOW, SONG_PATH_INTRO } from "@/copy/playlists";
import {
  MIX_MAX_LENGTH,
  PATH_DEFAULT_LENGTH,
  PATH_MIN_LENGTH,
  type PickedSong,
  SEASONAL_DEFAULT,
  type SeasonalChoice as Seasonal,
  type SongMixResponse,
  lengthProblem,
  useMakePath,
  useSongMixBackbones,
} from "@/lib/songMix";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input, Label, Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

import { SeasonalChoice } from "./SeasonalChoice";
import { SongMixList } from "./SongMixList";
import { SongPicker } from "./SongPicker";

/** What a result was made from: its title and default name come from here, not from the form as it is now. */
interface MadePath {
  id: number;
  request: PathRequest;
  startTitle: string;
  endTitle: string;
  data: SongMixResponse;
}
type PathRequest = Parameters<ReturnType<typeof useMakePath>["mutate"]>[0];

export function SongPath() {
  const [start, setStart] = useState<PickedSong>();
  const [end, setEnd] = useState<PickedSong>();
  const [length, setLength] = useState(String(PATH_DEFAULT_LENGTH));
  const [backbone, setBackbone] = useState("");
  const [seasonal, setSeasonal] = useState<Seasonal>(SEASONAL_DEFAULT);
  const [made, setMade] = useState<MadePath>();
  const backbones = useSongMixBackbones();
  const path = useMakePath();
  const same = Boolean(start && end && start.fileId === end.fileId);
  const lengthNumber = Math.round(Number(length));
  const lengthIssue = lengthProblem(lengthNumber, PATH_MIN_LENGTH, MIX_MAX_LENGTH, "The path length");
  const ready = Boolean(start && end && !same);
  const request: PathRequest | undefined =
    start && end
      ? {
          start_file_id: start.fileId,
          end_file_id: end.fileId,
          length: lengthNumber,
          backbone_id: backbone || undefined,
          seasonal_songs: seasonal,
        }
      : undefined;
  const stale = made !== undefined && JSON.stringify(made.request) !== JSON.stringify(request);
  const hint = !start
    ? "Pick a start song to make a path."
    : !end
      ? "Pick an end song to make a path."
      : same
        ? undefined
        : lengthIssue;

  return (
    <>
      <Card>
        <CardTitle>Song path</CardTitle>
        <p className="mb-4 text-sm text-muted">{SONG_PATH_INTRO}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <SongPicker label="Find a start song" picked={start} onPick={setStart} />
          <SongPicker label="Find an end song" picked={end} onPick={setEnd} />
        </div>
        {start && end && start.fileId === end.fileId && (
          <Status kind="empty" className="mt-2">
            Pick two different songs.
          </Status>
        )}
        <div className="mt-4">
          <Button
            tone="primary"
            disabled={!ready || path.isPending || lengthIssue !== undefined}
            onClick={() => {
              if (!request || !start || !end) return;
              path.mutate(request, {
                onSuccess: (data) =>
                  setMade((previous) => ({
                    id: (previous?.id ?? 0) + 1,
                    request,
                    startTitle: start.title,
                    endTitle: end.title,
                    data,
                  })),
              });
            }}
          >
            {path.isPending ? "Walking…" : "Make path"}
          </Button>
          {hint && <p className="mt-2 text-sm text-muted">{hint}</p>}
        </div>
        <Explain id="playlists.song-path" title="How does it work?">
          {SONG_PATH_HOW}
        </Explain>
        <Advanced id="playlists.song-path" title="Song path options">
          <div className="flex flex-wrap gap-4">
            <Label text={`Songs in the path (${PATH_MIN_LENGTH} to ${MIX_MAX_LENGTH})`}>
              <Input
                className="w-32"
                type="number"
                min={PATH_MIN_LENGTH}
                max={MIX_MAX_LENGTH}
                value={length}
                onChange={(event) => setLength(event.target.value)}
              />
            </Label>
            <Label text="Sound model">
              <Select className="w-40" value={backbone} onChange={(event) => setBackbone(event.target.value)}>
                <option value="">Default ({backbones.data?.default ?? "…"})</option>
                {backbones.data?.backbones.map((b) => (
                  <option key={b.backbone_id} value={b.backbone_id}>
                    {b.backbone_id} ({b.songs} songs)
                  </option>
                ))}
              </Select>
            </Label>
            <SeasonalChoice value={seasonal} onChange={setSeasonal} />
          </div>
          <p className="mt-3 text-sm text-muted">{SONG_MIX_BACKBONE}</p>
          <p className="mt-2 text-sm text-muted">{SONG_PATH_ADVANCED}</p>
        </Advanced>
        {path.isError && (
          <Status kind="error" className="mt-2">
            {path.error.message}
          </Status>
        )}
      </Card>
      {made && (
        <>
          {stale && (
            <Status kind="empty">The songs or options changed. Press Make path to update the result below.</Status>
          )}
          <SongMixList
            key={made.id}
            title={`${made.startTitle} to ${made.endTitle}`}
            songs={made.data.songs}
            scoreLabel="Similarity to the song before"
            defaultName={`Path ${made.startTitle} to ${made.endTitle}`.trim()}
            requested={made.request.length}
          />
        </>
      )}
    </>
  );
}
