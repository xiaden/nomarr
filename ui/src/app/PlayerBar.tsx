import { Pause, Play, X } from "lucide-react";

import { usePlayer } from "@/lib/player";

function clock(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** The now-playing bar along the bottom of every page. */
export function PlayerBar() {
  const player = usePlayer();
  if (!player.song) return null;
  const { song } = player;
  return (
    <div
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 backdrop-blur md:left-56"
      role="region"
      aria-label="Now playing"
    >
      <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-2 md:px-8">
        <button
          type="button"
          aria-label={player.playing ? "Pause" : "Play"}
          onClick={() => player.toggle(song)}
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-accent-ink"
        >
          {player.playing ? <Pause className="size-5" /> : <Play className="size-5" />}
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm">
            {song.title}
            {song.artist && <span className="text-muted"> · {song.artist}</span>}
          </p>
          {player.error ? (
            <p className="truncate text-xs text-alert">{player.error}</p>
          ) : (
            <div className="flex items-center gap-2 text-xs tabular-nums text-faint">
              <span>{clock(player.position)}</span>
              <input
                type="range"
                aria-label="Position"
                min={0}
                max={player.duration || 0}
                step={1}
                value={Math.min(player.position, player.duration || 0)}
                onChange={(event) => player.seek(Number(event.target.value))}
                className="h-1 flex-1 accent-[var(--accent)]"
              />
              <span>{clock(player.duration)}</span>
            </div>
          )}
        </div>
        <button
          type="button"
          aria-label="Close player"
          onClick={player.stop}
          className="rounded-lg p-2 text-muted hover:bg-raised"
        >
          <X className="size-4" />
        </button>
      </div>
    </div>
  );
}
