import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Info } from "lucide-react";
import { Popover } from "radix-ui";
import { useState } from "react";

import { api, unwrap } from "@/lib/api";
import { PlayButton } from "@/ui/PlayButton";

/** An (i) button that opens, beside it, what a genre is: Wikipedia's account, its family and typical songs. */
export function GenreInfo({ genre }: { genre: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          className="grid size-6 place-items-center rounded-full text-faint hover:bg-raised hover:text-text focus-visible:outline-2 focus-visible:outline-accent"
          aria-label={`What is ${genre}?`}
          title={`What is ${genre}?`}
        >
          <Info className="size-3.5" />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side="right"
          align="start"
          sideOffset={8}
          collisionPadding={16}
          className="z-50 flex max-h-[min(32rem,var(--radix-popover-content-available-height))] w-80 flex-col gap-3 overflow-y-auto rounded-card border border-line bg-surface p-4 text-sm shadow-xl"
        >
          {open && <AboutBody genre={genre} />}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function AboutBody({ genre }: { genre: string }) {
  const about = useQuery({
    queryKey: ["curate", "about", genre],
    queryFn: async () => unwrap(await api.GET("/api/web/genre-sound/about", { params: { query: { genre } } })),
    staleTime: 10 * 60_000,
  });
  const data = about.data;
  return (
    <>
      <div>
        <p className="text-base font-semibold">{genre}</p>
        {data && (
          <p className="text-xs text-faint">
            {data.family !== genre ? `${data.family} family · ` : ""}
            {data.songs.toLocaleString()} of your songs
          </p>
        )}
      </div>
      {about.isPending && <p className="text-muted">Looking it up…</p>}
      {about.error && <p className="text-alert">{about.error.message}</p>}
      {data?.wiki && (
        <div className="flex flex-col gap-1.5">
          {data.wiki.description && <p className="italic text-muted">{data.wiki.description}</p>}
          <p className="line-clamp-[8] leading-relaxed">{data.wiki.extract}</p>
          <p className="flex flex-wrap items-center gap-x-2 text-xs text-faint">
            <a
              className="inline-flex items-center gap-1 text-accent hover:underline"
              href={data.wiki.url}
              target="_blank"
              rel="noreferrer"
            >
              {data.wiki.title} on Wikipedia <ExternalLink className="size-3" />
            </a>
            <span>Text from Wikipedia, CC BY-SA 4.0</span>
          </p>
        </div>
      )}
      {data?.wiki_state === "none" && <p className="text-muted">Wikipedia has no article for this genre.</p>}
      {data?.wiki_state === "unavailable" && (
        <p className="text-muted">Wikipedia couldn&rsquo;t be reached; try again in a few minutes.</p>
      )}
      {data && data.examples.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-xs font-medium uppercase tracking-wide text-faint">Most typical in your library</p>
          <ul className="flex flex-col gap-1">
            {data.examples.map((song) => (
              <li key={song.file_id} className="flex items-center gap-2">
                <PlayButton song={{ fileId: song.file_id, title: song.title, artist: song.artist }} />
                <span
                  className="min-w-0 flex-1 truncate"
                  title={`${song.votes} of ${song.voters} sound-alikes are ${genre} too`}
                >
                  {song.title} <span className="text-faint">· {song.artist}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {data && data.often_with.length > 0 && (
        <p className="text-muted">
          <span className="text-xs font-medium uppercase tracking-wide text-faint">Often with </span>
          {data.often_with.map((vote) => vote.name).join(" · ")}
        </p>
      )}
    </>
  );
}
