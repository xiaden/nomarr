import { Pause, Play, X } from "lucide-react";

import { clock } from "@/lib/format";
import { usePlayer } from "@/lib/player";

/** The now-playing bar along the bottom of every page. */
export function PlayerBar() {
  const player = usePlayer();
  if (!player.song) return null;
  const { song } = player;
  // On a phone it rides above the bottom bar (4rem tall, plus the safe area).
  return (
    <div
      className="motion-player fixed inset-x-0 bottom-0 z-30 bg-surface shadow-player max-md:bottom-[calc(4rem+env(safe-area-inset-bottom))]"
      role="region"
      aria-label="Now playing"
    >
      <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-2 md:px-8">
        <button
          type="button"
          aria-label={player.playing ? "Pause" : "Play"}
          onClick={() => player.toggle(song)}
          className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-accent text-accent-ink transition-[background-color,scale] duration-press ease-enter hover:bg-accent-hover motion-safe:active:scale-[0.94]"
        >
          {player.playing ? (
            <Pause key="pause" className="motion-icon size-5" />
          ) : (
            <Play key="play" className="motion-icon size-5" />
          )}
        </button>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm">
            {song.title}
            {song.artist && <span className="text-muted"> · {song.artist}</span>}
          </p>
          {player.error ? (
            <p className="truncate text-xs text-alert">{player.error}</p>
          ) : (
            <div className="flex items-center gap-2 text-xs tabular-nums text-muted">
              <span>{clock(player.position)}</span>
              <input
                type="range"
                aria-label="Position"
                min={0}
                max={player.duration || 0}
                step={1}
                value={Math.min(player.position, player.duration || 0)}
                onChange={(event) => player.seek(Number(event.target.value))}
                className="h-6 flex-1 cursor-pointer accent-[var(--accent)]"
              />
              <span>{clock(player.duration)}</span>
            </div>
          )}
        </div>
        <button
          type="button"
          aria-label="Close player"
          onClick={player.stop}
          className="grid size-10 place-items-center rounded-lg text-muted transition-colors duration-fast ease-enter hover:bg-raised"
        >
          <X className="size-4" />
        </button>
      </div>
    </div>
  );
}
