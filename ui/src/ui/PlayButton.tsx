import { LoaderCircle, Pause, Play } from "lucide-react";

import { cn } from "@/lib/cn";
import { usePlayer, type PlayableSong } from "@/lib/player";

/** Play / pause one song in the app's player. */
export function PlayButton({ song, className }: { song: PlayableSong; className?: string }) {
  const player = usePlayer();
  const current = player.song?.fileId === song.fileId;
  const Icon = current && player.loading ? LoaderCircle : current && player.playing ? Pause : Play;
  return (
    <button
      type="button"
      aria-label={current && player.playing ? `Pause ${song.title}` : `Play ${song.title}`}
      onClick={(event) => {
        event.stopPropagation();
        player.toggle(song);
      }}
      className={cn(
        "inline-flex size-8 shrink-0 [@media(pointer:coarse)]:size-10 items-center justify-center rounded-full text-muted transition-[color,background-color,scale] duration-fast ease-enter hover:bg-raised hover:text-accent motion-safe:active:scale-[0.94]",
        current && "bg-accent/15 text-accent",
        className,
      )}
    >
      <Icon
        key={String(current && player.playing)}
        className={cn("motion-icon size-4", current && player.loading && "animate-spin")}
      />
    </button>
  );
}
