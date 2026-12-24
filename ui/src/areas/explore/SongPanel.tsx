import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { BACKBONES, MOOD_TIERS, MOOD_WHY, MUSICBRAINZ_IDS, SIMILAR_WHY } from "@/copy/explore";
import { api, unwrap } from "@/lib/api";
import { musicBrainzLinks } from "@/lib/musicbrainz";
import { usePreferences } from "@/lib/preferences";
import {
  type Song,
  moodsOf,
  songLabel,
  toPlayable,
  useBackbones,
  useMoodExplanation,
  useSimilar,
  valuesOf,
} from "@/lib/songs";
import { Button } from "@/ui/Button";
import { DownloadPlaylist } from "@/ui/DownloadPlaylist";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { Status } from "@/ui/Status";
import { Sheet } from "@/ui/Sheet";
import { Segmented } from "@/ui/Segmented";

import { strongestTierMoods } from "./moods";

const TIERS = ["strict", "regular", "loose"] as const;

/** Each head's loose / regular / strict cut-offs, by head name (the same query as Research's threshold editor). */
function useCutoffs(enabled: boolean) {
  return useQuery({
    queryKey: ["research", "thresholds"],
    enabled,
    queryFn: async () => unwrap(await api.GET("/api/web/calibration/thresholds")),
    select: (data) => new Map(data.heads.map((head) => [head.head, head.thresholds])),
  });
}

function Chip({ children, tone = "plain" }: { children: string; tone?: "plain" | "accent" }) {
  return (
    <span
      className={`rounded-full px-2.5 py-0.5 text-xs ${tone === "accent" ? "bg-accent/10 text-accent" : "bg-raised text-muted"}`}
    >
      {children}
    </span>
  );
}

function MoodWhy({ song }: { song: Song }) {
  const prefs = usePreferences();
  const open = prefs.isLayerOpen("explain:explore.mood-why");
  const explanation = useMoodExplanation(song.file_id, open);
  const cutoffs = useCutoffs(open);
  return (
    <Explain id="explore.mood-why" title="Why these moods?">
      <p className="mb-3">{MOOD_WHY}</p>
      {explanation.isLoading && <Status kind="loading">Working it out…</Status>}
      {explanation.isError && <Status kind="error">{explanation.error.message}</Status>}
      {explanation.data && !explanation.data.available && <p>This song hasn't been analysed yet.</p>}
      {explanation.data?.available && explanation.data.heads.every((row) => row.raw === row.calibrated) && (
        <p className="mb-2 text-xs text-muted">
          Calibration hasn't moved any of these scores yet, so raw and calibrated match: the shared scale is still the
          heads' own.
        </p>
      )}
      {explanation.data?.available && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-1 font-normal">Quality</th>
                <th className="pr-3 font-normal">Raw</th>
                <th className="pr-3 font-normal">Calibrated</th>
                <th className="pr-3 font-normal" title="loose / regular / strict">
                  Cut-offs
                </th>
                <th className="font-normal">Tier</th>
              </tr>
            </thead>
            <tbody>
              {explanation.data.heads.map((row) => {
                const cut = cutoffs.data?.get(row.head);
                const held = !row.tier && cut !== undefined && row.calibrated >= cut.loose;
                return (
                  <tr key={`${row.head}:${row.label}`} className={row.tier ? "text-text" : "text-muted"}>
                    <td className="py-0.5 pr-2">
                      {row.label} <span className="text-muted">· {row.backbone}</span>
                    </td>
                    <td className="pr-3 tabular-nums">{row.raw?.toFixed(3) ?? "—"}</td>
                    <td className="pr-3 tabular-nums">{row.calibrated.toFixed(3)}</td>
                    <td className="pr-3 whitespace-nowrap tabular-nums">
                      {cut ? `${cut.loose} / ${cut.regular} / ${cut.strict}` : "—"}
                    </td>
                    <td>
                      {row.tier ?? "—"}
                      {held && <span className="block text-muted">held back by variation cap or opposite mood</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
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
        <div className="flex items-center gap-2">
          {/* A link, so it navigates like one; the classes match the shared small Button. */}
          <Link
            to={`/playlists?start=song&song=${encodeURIComponent(song.file_id)}&auto=1`}
            className="inline-flex h-8 items-center justify-center rounded-lg bg-raised px-3 text-sm font-medium text-text transition-colors hover:bg-hover pointer-coarse:h-11"
          >
            Make a mix
          </Link>
          {!asked && (
            <Button size="sm" tone="primary" onClick={() => setAsked(true)}>
              Find similar
            </Button>
          )}
        </div>
      </div>
      <Advanced id="explore.backbone" title="Which model listens">
        {backbones.data && backbone && (
          <Segmented
            label="Which model listens"
            value={backbone}
            options={backbones.data.backbones}
            onChange={setChosen}
            className="flex-wrap"
          />
        )}
        <p className="mt-2 text-xs text-muted">{BACKBONES}</p>
      </Advanced>
      {similar.isLoading && (
        <Status kind="loading" className="mt-2">
          Listening for neighbours…
        </Status>
      )}
      {similar.isError && (
        <Status kind="error" className="mt-2">
          {similar.error.message}
        </Status>
      )}
      <ul className="mt-3 flex flex-col gap-2">
        {similar.data?.map(({ song: other, score }) => {
          const shared = [...new Set([...moodsOf(other), ...valuesOf(other, "genre")])].filter((value) =>
            mine.has(value),
          );
          return (
            <li key={other.file_id} className="rounded-lg bg-raised px-3 py-2">
              <div className="flex items-center justify-between gap-2">
                <PlayButton song={toPlayable(other)} />
                <span className="min-w-0 flex-1 truncate">
                  {songLabel(other)} <span className="text-muted">· {other.artist}</span>
                </span>
                <span className="shrink-0 text-xs tabular-nums text-accent">{score.toFixed(3)}</span>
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
      {similar.data && similar.data.length > 0 && (
        <DownloadPlaylist
          fileIds={similar.data.map(({ song: other }) => other.file_id)}
          defaultName={`Like ${songLabel(song)}`}
        />
      )}
      {asked && (
        <Explain id="explore.similar-why" title="What makes songs similar?">
          {SIMILAR_WHY}
        </Explain>
      )}
    </section>
  );
}

function MusicBrainz({ song }: { song: Song }) {
  const links = musicBrainzLinks(song);
  if (links.length === 0) return null;
  return (
    <section className="mt-6">
      <h3 className="mb-2 font-medium">MusicBrainz</h3>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        {links.map((link) => (
          <div key={`${link.label}-${link.id}`} className="contents">
            <dt className="text-muted">{link.label}</dt>
            <dd className="min-w-0 truncate">
              <a
                href={link.url}
                target="_blank"
                rel="noreferrer noopener"
                className="font-mono text-xs text-accent hover:underline"
              >
                {link.id}
              </a>
            </dd>
          </div>
        ))}
      </dl>
      <Explain id="explore.musicbrainz" title="Where do these come from?">
        {MUSICBRAINZ_IDS}
      </Explain>
    </section>
  );
}

/** Side panel for one song: its moods (and why), similar tracks, raw tags. */
export function SongPanel({ song, onClose }: { song: Song | null; onClose: () => void }) {
  return (
    <Sheet
      open={song !== null}
      onOpenChange={(open) => !open && onClose()}
      side="right"
      title={song ? songLabel(song) : ""}
      titleAdornment={song && <PlayButton song={toPlayable(song)} />}
      description={song ? [song.artist, song.album].filter(Boolean).join(" · ") : undefined}
    >
      {song && (
        <>
          <section className="mt-5">
            <h3 className="mb-2 font-medium">Moods</h3>
            {moodsOf(song).length === 0 && <p className="text-sm text-muted">No moods yet.</p>}
            {TIERS.map((tier) => {
              const moods = strongestTierMoods(song).get(tier) ?? [];
              return moods.length ? (
                <div key={tier} className="mb-2 flex flex-wrap items-center gap-1.5">
                  <span className="w-16 text-xs text-muted">{tier}</span>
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
          <MusicBrainz song={song} />
          <Similar song={song} />
          <Advanced id="explore.raw-tags" title="Everything Nomarr knows">
            <p className="mb-2 break-all text-xs text-muted">{song.path}</p>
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
    </Sheet>
  );
}
