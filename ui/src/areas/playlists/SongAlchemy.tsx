import { X } from "lucide-react";
import { useState } from "react";

import { ALCHEMY_ADVANCED, ALCHEMY_HOW, ALCHEMY_INTRO, SONG_MIX_BACKBONE } from "@/copy/playlists";
import {
  ALCHEMY_DEFAULT_COUNT,
  ALCHEMY_MAX_SEEDS,
  ALCHEMY_MAX_WEIGHT,
  ALCHEMY_MIN_WEIGHT,
  clampWeight,
  lengthProblem,
  MIX_MAX_LENGTH,
  type PickedSong,
  SEASONAL_DEFAULT,
  type SeasonalChoice as Seasonal,
  type SongMixResponse,
  useMakeAlchemy,
  useSongMixBackbones,
} from "@/lib/songMix";
import { Button, IconButton } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input, Label, Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";

import { SeasonalChoice } from "./SeasonalChoice";
import { SongMixList } from "./SongMixList";
import { SongPicker } from "./SongPicker";

interface Weighted {
  song: PickedSong;
  weight: string;
}

/** One side of the mix: a picker that adds songs, and the chosen songs with a weight each (weights are an Advanced tool). */
function Side({
  title,
  label,
  items,
  onChange,
  showWeights,
  showPicker = true,
  otherSide = [],
}: {
  title: string;
  label: string;
  items: Weighted[];
  onChange: (items: Weighted[]) => void;
  showWeights: boolean;
  showPicker?: boolean;
  /** The songs on the other side; a song cannot be on both. */
  otherSide?: Weighted[];
}) {
  const full = items.length >= ALCHEMY_MAX_SEEDS;
  return (
    <div>
      <h3 className="mb-2 font-medium">{title}</h3>
      {showPicker && (
        <SongPicker
          label={label}
          blocked={
            full
              ? `This side has the most songs it can take (${ALCHEMY_MAX_SEEDS}). Remove one to add another.`
              : undefined
          }
          markFor={(fileId) =>
            items.some((item) => item.song.fileId === fileId)
              ? "Added"
              : otherSide.some((item) => item.song.fileId === fileId)
                ? "On the other side"
                : undefined
          }
          none="Search, then pick songs to add."
          onPick={(song) => {
            if (!full && !items.some((item) => item.song.fileId === song.fileId)) {
              onChange([...items, { song, weight: "1" }]);
            }
          }}
        />
      )}
      <ul className="mt-2 text-sm">
        {items.map((item, index) => (
          <li key={item.song.fileId} className="flex items-center gap-2 py-1">
            <span className="min-w-0 flex-1 truncate">
              {item.song.title} · {item.song.artist}
            </span>
            {showWeights && (
              <Input
                className="w-20"
                type="number"
                step={0.1}
                min={ALCHEMY_MIN_WEIGHT}
                max={ALCHEMY_MAX_WEIGHT}
                aria-label={`Weight of ${item.song.title}`}
                value={item.weight}
                onChange={(event) =>
                  onChange(items.map((other, i) => (i === index ? { ...other, weight: event.target.value } : other)))
                }
              />
            )}
            <IconButton
              label={`Remove ${item.song.title}`}
              tone="ghostDanger"
              onClick={() => onChange(items.filter((_, i) => i !== index))}
            >
              <X className="size-4" />
            </IconButton>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** What a result was made from: its name comes from here, not from the form as it is now. */
interface MadeMix {
  id: number;
  request: AlchemyRequest;
  firstTitle: string;
  data: SongMixResponse;
}
type AlchemyRequest = Parameters<ReturnType<typeof useMakeAlchemy>["mutate"]>[0];

export function SongAlchemy() {
  const [added, setAdded] = useState<Weighted[]>([]);
  const [subtracted, setSubtracted] = useState<Weighted[]>([]);
  const [count, setCount] = useState(String(ALCHEMY_DEFAULT_COUNT));
  const [backbone, setBackbone] = useState("");
  const [seasonal, setSeasonal] = useState<Seasonal>(SEASONAL_DEFAULT);
  const [made, setMade] = useState<MadeMix>();
  const backbones = useSongMixBackbones();
  const mix = useMakeAlchemy();
  const countNumber = Math.round(Number(count));
  const countIssue = lengthProblem(countNumber, 1, MIX_MAX_LENGTH, "The mix length");
  const body = (items: Weighted[]) =>
    items.map((item) => ({ file_id: item.song.fileId, weight: clampWeight(item.weight) }));
  const request: AlchemyRequest = {
    add: body(added),
    subtract: body(subtracted),
    count: countNumber,
    backbone_id: backbone || undefined,
    seasonal_songs: seasonal,
  };
  const stale = made !== undefined && JSON.stringify(made.request) !== JSON.stringify(request);
  const hint = added.length === 0 ? "Pick at least one song to add to make a mix." : countIssue;

  return (
    <>
      <Card>
        <CardTitle>Song alchemy</CardTitle>
        <p className="mb-4 text-sm text-muted">{ALCHEMY_INTRO}</p>
        <div className="grid gap-6 sm:grid-cols-2">
          <Side
            title="More like these"
            label="Find a song to add"
            items={added}
            onChange={setAdded}
            otherSide={subtracted}
            showWeights={false}
          />
          <Side
            title="Less like these"
            label="Find a song to subtract"
            items={subtracted}
            onChange={setSubtracted}
            otherSide={added}
            showWeights={false}
          />
        </div>
        <div className="mt-4">
          <Button
            tone="primary"
            disabled={added.length === 0 || mix.isPending || countIssue !== undefined}
            onClick={() => {
              const firstTitle = added[0]?.song.title ?? "mix";
              mix.mutate(request, {
                onSuccess: (data) =>
                  setMade((previous) => ({ id: (previous?.id ?? 0) + 1, request, firstTitle, data })),
              });
            }}
          >
            {mix.isPending ? "Mixing…" : "Make mix"}
          </Button>
          {hint && <p className="mt-2 text-sm text-muted">{hint}</p>}
        </div>
        <Explain id="playlists.song-alchemy" title="How does it work?">
          {ALCHEMY_HOW}
        </Explain>
        <Advanced id="playlists.song-alchemy" title="Song alchemy options">
          <div className="grid gap-6 sm:grid-cols-2">
            <Side title="Weights: added" label="" items={added} onChange={setAdded} showWeights showPicker={false} />
            <Side
              title="Weights: subtracted"
              label=""
              items={subtracted}
              onChange={setSubtracted}
              showWeights
              showPicker={false}
            />
          </div>
          <div className="mt-4 flex flex-wrap gap-4">
            <Label text={`Songs in the mix (1 to ${MIX_MAX_LENGTH})`}>
              <Input
                className="w-32"
                type="number"
                min={1}
                max={MIX_MAX_LENGTH}
                value={count}
                onChange={(event) => setCount(event.target.value)}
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
          <p className="mt-2 text-sm text-muted">{ALCHEMY_ADVANCED}</p>
        </Advanced>
        {mix.isError && (
          <Status kind="error" className="mt-2">
            {mix.error.message}
          </Status>
        )}
      </Card>
      {made && (
        <>
          {stale && (
            <Status kind="empty">The songs or options changed. Press Make mix to update the result below.</Status>
          )}
          <SongMixList
            key={made.id}
            title="Your mix"
            songs={made.data.songs}
            scoreLabel="Similarity to the target"
            defaultName={`Alchemy ${made.firstTitle}`}
            requested={made.request.count}
          />
        </>
      )}
    </>
  );
}
