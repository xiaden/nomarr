import { X } from "lucide-react";
import { Dialog } from "radix-ui";
import { useState } from "react";

import { BACKBONES, MOOD_TIERS, MOOD_WHY, SHARES_HOW, SIMILAR_WHY } from "@/copy/explore";
import { usePreferences } from "@/lib/preferences";
import { moodsOf, sharesOf, type Song, useBackbones, useMoodExplanation, useSimilar, valuesOf } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";

const TIERS = ["strict", "regular", "loose"] as const;

function Chip({ children, tone = "plain" }: { children: string; tone?: "plain" | "accent" }) {
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs ${tone === "accent" ? "bg-accent/15 text-accent" : "bg-raised text-muted"}`}
    >
      {children}
    </span>
  );
}

function MoodWhy({ song }: { song: Song }) {
  const prefs = usePreferences();
  const open = prefs.isLayerOpen("explain:explore.mood-why");
  const explanation = useMoodExplanation(song.file_id, open);
  return (
    <Explain id="explore.mood-why" title="Why these moods?">
      <p className="mb-3">{MOOD_WHY}</p>
      {explanation.isLoading && <p className="text-faint">Working it out…</p>}
      {explanation.data && !explanation.data.available && <p>This song hasn't been analysed yet.</p>}
      {explanation.data?.available && explanation.data.heads.every((row) => row.raw === row.calibrated) && (
        <p className="mb-2 text-xs text-faint">
          Calibration hasn't moved any of these scores yet, so raw and calibrated match: the shared scale is still the
          heads' own.
        </p>
      )}
      {explanation.data?.available && (
        <table className="w-full text-xs">
          <thead className="text-left text-faint">
            <tr>
              <th className="py-1 font-normal">Quality</th>
              <th className="font-normal">Raw</th>
              <th className="font-normal">Calibrated</th>
              <th className="font-normal">Tier</th>
            </tr>
          </thead>
          <tbody>
            {explanation.data.heads.map((row) => (
              <tr key={`${row.head}:${row.label}`} className={row.tier ? "text-text" : "text-faint"}>
                <td className="py-0.5 pr-2">
                  {row.label} <span className="text-faint">· {row.backbone}</span>
                </td>
                <td className="tabular-nums">{row.raw?.toFixed(3) ?? "—"}</td>
                <td className="tabular-nums">{row.calibrated.toFixed(3)}</td>
                <td>{row.tier ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Explain>
  );
}

function Similar({ song }: { song: Song }) {
  const backbones = useBackbones();
  const [chosen, setChosen] = useState<string | undefined>();
  const [asked, setAsked] = useState(false);
  const backbone = chosen ?? backbones.data?.backbones[0];
  const similar = useSimilar(asked ? song.file_id : undefined, backbone);
  const mine = new Set([...moodsOf(song), ...valuesOf(song, "genre")]);

  return (
    <section className="mt-6">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">Sounds like this</h3>
        {!asked && (
          <Button size="sm" tone="primary" onClick={() => setAsked(true)}>
            Find similar
          </Button>
        )}
      </div>
      <Advanced id="explore.backbone" title="Which model listens">
        <div className="flex flex-wrap gap-2">
          {backbones.data?.backbones.map((name) => (
            <Button key={name} size="sm" tone={name === backbone ? "primary" : "quiet"} onClick={() => setChosen(name)}>
              {name}
            </Button>
          ))}
        </div>
        <p className="mt-2 text-xs text-faint">{BACKBONES}</p>
      </Advanced>
      {similar.isLoading && <p className="mt-2 text-sm text-faint">Listening for neighbours…</p>}
      {similar.isError && <p className="mt-2 text-sm text-alert">{similar.error.message}</p>}
      <ul className="mt-3 flex flex-col gap-2">
        {similar.data?.map(({ song: other, score }) => {
          const shared = [...new Set([...moodsOf(other), ...valuesOf(other, "genre")])].filter((value) =>
            mine.has(value),
          );
          return (
            <li key={other.file_id} className="rounded-lg bg-raised/60 px-3 py-2">
              <div className="flex items-center justify-between gap-2">
                <PlayButton
                  song={{
                    fileId: other.file_id,
                    title: other.title ?? other.path.split("/").pop() ?? "",
                    artist: other.artist,
                  }}
                />
                <span className="min-w-0 flex-1 truncate">
                  {other.title ?? other.path.split("/").pop()} <span className="text-muted">· {other.artist}</span>
                </span>
                <span className="shrink-0 text-xs tabular-nums text-accent">{score.toFixed(2)}</span>
              </div>
              {shared.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {shared.slice(0, 6).map((value) => (
                    <Chip key={value}>{value}</Chip>
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      {asked && (
        <Explain id="explore.similar-why" title="What makes songs similar?">
          {SIMILAR_WHY}
        </Explain>
      )}
    </section>
  );
}

/** How much of the song reads as each head's class ("40% happy"). */
function Shares({ song }: { song: Song }) {
  const shares = sharesOf(song);
  if (shares.length === 0) return null;
  return (
    <section className="mt-5">
      <h3 className="mb-2 font-medium">How much of the song</h3>
      <ul className="space-y-1.5">
        {shares.map((share) => (
          <li key={share.slug} className="grid grid-cols-[8rem_1fr_2.5rem] items-center gap-2 text-sm">
            <span className="truncate text-muted">{share.name}</span>
            <span className="h-1.5 overflow-hidden rounded-full bg-raised" aria-hidden>
              <span className="block h-full rounded-full bg-accent" style={{ width: `${share.percent}%` }} />
            </span>
            <span className="text-right tabular-nums">{share.percent}%</span>
          </li>
        ))}
      </ul>
      <Explain id="explore.shares" title="How are these measured?">
        {SHARES_HOW}
      </Explain>
    </section>
  );
}

/** Side panel for one song: its moods (and why), how much of it each quality covers, similar tracks, raw tags. */
export function SongPanel({ song, onClose }: { song: Song | null; onClose: () => void }) {
  return (
    <Dialog.Root open={song !== null} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <Dialog.Content className="fixed inset-y-0 right-0 z-50 w-[min(100vw,30rem)] overflow-y-auto border-l border-line bg-surface p-6">
          {song && (
            <>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <PlayButton
                      song={{
                        fileId: song.file_id,
                        title: song.title ?? song.path.split("/").pop() ?? "",
                        artist: song.artist,
                      }}
                    />
                    <Dialog.Title className="text-lg font-semibold">
                      {song.title ?? song.path.split("/").pop()}
                    </Dialog.Title>
                  </div>
                  <Dialog.Description className="text-muted">
                    {[song.artist, song.album].filter(Boolean).join(" · ")}
                  </Dialog.Description>
                </div>
                <Dialog.Close className="rounded p-1 text-muted hover:text-text" aria-label="Close">
                  <X className="size-5" />
                </Dialog.Close>
              </div>
              <section className="mt-5">
                <h3 className="mb-2 font-medium">Moods</h3>
                {moodsOf(song).length === 0 && <p className="text-sm text-faint">No moods yet.</p>}
                {TIERS.map((tier) => {
                  const moods = moodsOf(song, tier);
                  return moods.length ? (
                    <div key={tier} className="mb-2 flex flex-wrap items-center gap-1.5">
                      <span className="w-16 text-xs text-faint">{tier}</span>
                      {moods.map((mood) => (
                        <Chip key={mood} tone={tier === "strict" ? "accent" : "plain"}>
                          {mood}
                        </Chip>
                      ))}
                    </div>
                  ) : null;
                })}
                <Explain id="explore.tiers" title="What are tiers?">
                  {MOOD_TIERS}
                </Explain>
                <MoodWhy song={song} />
              </section>
              <Shares song={song} />
              <Similar song={song} />
              <Advanced id="explore.raw-tags" title="Everything Nomarr knows">
                <p className="mb-2 break-all text-xs text-faint">{song.path}</p>
                <table className="w-full text-xs">
                  <tbody>
                    {song.tags.map((tag, index) => (
                      <tr key={`${tag.key}-${index}`}>
                        <td className={`py-0.5 pr-3 align-top ${tag.is_nomarr ? "text-accent" : "text-muted"}`}>
                          {tag.key}
                        </td>
                        <td className="break-all">{tag.value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Advanced>
            </>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
