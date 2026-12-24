import { X } from "lucide-react";

import { ALCHEMY_MAX_SEEDS, ALCHEMY_MAX_WEIGHT, ALCHEMY_MIN_WEIGHT, type PickedSong } from "@/lib/songMix";
import { IconButton } from "@/ui/Button";
import { Input } from "@/ui/Field";

import { SongPicker } from "./SongPicker";

/**
 * One side of a blend: a picker that adds songs, and the chosen songs, each with a remove button (and a weight box when
 * weights are shown: they are a power tool). A song cannot be on both sides, and each side takes at most 20.
 */
export function BlendSide({
  title,
  label,
  songs,
  onAdd,
  onRemove,
  otherSide = [],
  showPicker = true,
  weights,
  onWeight,
}: {
  title: string;
  label: string;
  songs: PickedSong[];
  onAdd?: (song: PickedSong) => void;
  onRemove: (fileId: string) => void;
  /** The songs on the other side. */
  otherSide?: PickedSong[];
  showPicker?: boolean;
  /** Typed weights by song; given only where weights are shown. */
  weights?: Readonly<Record<string, string>>;
  onWeight?: (fileId: string, value: string) => void;
}) {
  const full = songs.length >= ALCHEMY_MAX_SEEDS;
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
            songs.some((song) => song.fileId === fileId)
              ? "Added"
              : otherSide.some((song) => song.fileId === fileId)
                ? "On the other side"
                : undefined
          }
          none="Search, then pick songs to add."
          onPick={(song) => {
            if (!full && !songs.some((one) => one.fileId === song.fileId)) onAdd?.(song);
          }}
        />
      )}
      <ul className="mt-2 text-sm">
        {songs.map((song) => (
          <li key={song.fileId} className="flex items-center gap-2 py-1">
            <span className="min-w-0 flex-1 truncate">
              {song.title} · {song.artist}
            </span>
            {weights && (
              <Input
                className="w-20"
                type="number"
                step={0.1}
                min={ALCHEMY_MIN_WEIGHT}
                max={ALCHEMY_MAX_WEIGHT}
                aria-label={`Weight of ${song.title}`}
                value={weights[song.fileId] ?? "1"}
                onChange={(event) => onWeight?.(song.fileId, event.target.value)}
              />
            )}
            <IconButton
              label={`Remove ${song.title}`}
              tone="ghostDanger"
              className="pointer-coarse:size-11"
              onClick={() => onRemove(song.fileId)}
            >
              <X className="size-4" />
            </IconButton>
          </li>
        ))}
      </ul>
    </div>
  );
}
