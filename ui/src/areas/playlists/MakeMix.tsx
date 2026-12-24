import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import {
  MAKE_MIX_HOW,
  MIX_FORM_CHANGED,
  MIX_MOOD_NOTE,
  MIX_MOOD_START_NOTE,
  MIX_START_LABELS,
  SONG_MIX_BACKBONE,
  SONG_MIX_SEASONAL,
  ALCHEMY_ADVANCED,
  matchNote,
} from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import { MIX_MAX_LENGTH, type PickedSong, songCountLabel, useSongMixBackbones } from "@/lib/songMix";
import { songLabel, useSongsByIds } from "@/lib/songs";
import { Button } from "@/ui/Button";
import { Card } from "@/ui/Card";
import { DownloadPlaylist } from "@/ui/DownloadPlaylist";
import { Input, Label, Select } from "@/ui/Field";
import { IndexState } from "@/ui/IndexState";
import { Advanced, Explain } from "@/ui/Layers";
import { type ListSong, SongList } from "@/ui/SongList";
import { Status } from "@/ui/Status";

import { BlendSide } from "./BlendSide";
import {
  MIX_STARTS,
  MOOD_MIX_MAX_LENGTH,
  type Mood,
  MOODS,
  type MixForm,
  type MixRequest,
  type MixStart,
  lengthOf,
  mixName,
  mixProblem,
  mixRequest,
  parseMixParams,
  writeMixParams,
} from "./mixForm";
import { SeasonalChoice } from "./SeasonalChoice";
import { SongPicker } from "./SongPicker";

interface MixSong {
  fileId?: string | null;
  title: string;
  artist: string;
  /** How close it sounds; nothing when the mix was drawn from a mood alone, which measures no closeness. */
  score?: number | null;
}

async function makeMix(request: MixRequest): Promise<MixSong[]> {
  const rows = (songs: { file_id?: string | null; title: string; artist: string; score?: number | null }[]) =>
    songs.map((song) => ({ fileId: song.file_id, title: song.title, artist: song.artist, score: song.score }));
  if (request.kind === "mood") return rows(unwrap(await api.POST("/api/web/mood-mix", { body: request.body })).songs);
  if (request.kind === "path") {
    return rows(unwrap(await api.POST("/api/web/song-mix/path", { body: request.body })).songs);
  }
  return rows(unwrap(await api.POST("/api/web/song-mix/alchemy", { body: request.body })).songs);
}

/** What a result was made from: its name, its score label and its staleness come from here, not from the form as it is now. */
interface Made {
  id: number;
  key: string;
  form: MixForm;
  songs: MixSong[];
  requested: number;
}

/** Names for songs a form holds as ids: the ones just picked are known at once, the rest (from a link) are read in one call. */
function useSongNames(ids: readonly string[]) {
  const [known, setKnown] = useState<ReadonlyMap<string, PickedSong>>(new Map());
  const missing = ids.filter((id) => !known.has(id));
  const fetched = useSongsByIds(missing);
  const name = (id: string): PickedSong => {
    const have = known.get(id);
    if (have) return have;
    const song = fetched.data?.get(id);
    return song
      ? { fileId: id, title: songLabel(song), artist: song.artist ?? "" }
      : { fileId: id, title: "…", artist: "" };
  };
  const remember = (song: PickedSong) => setKnown((current) => new Map(current).set(song.fileId, song));
  return { name, remember };
}

function MoodChips({
  label,
  any,
  value,
  onChange,
}: {
  label: string;
  /** Offer "Any", for a mix that may do without a mood. */
  any?: boolean;
  value: Mood | "";
  onChange: (value: Mood | "") => void;
}) {
  const chip = (mood: Mood | "", text: string) => (
    <button
      key={mood || "any"}
      type="button"
      aria-pressed={value === mood}
      onClick={() => onChange(mood)}
      className="min-h-9 rounded-full bg-raised px-3.5 text-sm text-muted transition-colors duration-fast hover:text-text aria-pressed:bg-accent aria-pressed:text-accent-ink pointer-coarse:min-h-11"
    >
      {text}
    </button>
  );
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {any && chip("", "Any")}
      {MOODS.map((mood) => chip(mood, mood))}
    </div>
  );
}

/**
 * Make a mix: one screen for the four ways to start (a song, a mood, song to song, a blend). The form is the
 * address, so a link from the map or a song's sheet arrives filled in; the result is made by the button, and says when the
 * form has moved on since.
 */
export function MakeMix() {
  const [params, setParams] = useSearchParams();
  const form = useMemo(() => parseMixParams(params), [params]);
  const change = (patch: Partial<MixForm>) =>
    setParams((current) => writeMixParams(current, { ...parseMixParams(current), ...patch }), {
      replace: true,
      preventScrollReset: true,
    });
  const ids = [form.song, form.end, ...form.plus, ...form.minus].filter((id): id is string => Boolean(id));
  const { name, remember } = useSongNames(ids);
  const [weights, setWeights] = useState<Record<string, string>>({});
  const backbones = useSongMixBackbones();
  // A mood on its own is drawn from the songs' mood tiers; only a song kept to a mood needs the mood index.
  const needsIndex = form.start === "song" && Boolean(form.mood);
  const useMood = needsIndex || form.start === "mood";
  const moodStatus = useQuery({
    queryKey: ["mood-mix", "status"],
    enabled: needsIndex,
    queryFn: async () => unwrap(await api.GET("/api/web/mood-mix/status")),
    // A missing index starts building by itself, so keep asking until it is ready.
    refetchInterval: (query) => (query.state.data?.building || query.state.data?.ready === false ? 2000 : false),
  });
  const indexWaiting = needsIndex && moodStatus.data?.ready === false;
  const mix = useMutation({ mutationFn: makeMix });
  const [made, setMade] = useState<Made>();

  const problem = mixProblem(form);
  const request = problem ? undefined : mixRequest(form, weights);
  const key = JSON.stringify(request ?? null);
  const stale = made !== undefined && made.key !== key;
  const lengthIssue = problem?.includes("must be from") ? problem : undefined;
  const hint = indexWaiting ? undefined : problem;

  const make = () => {
    if (!request) return;
    const snapshot = form;
    mix.mutate(request, {
      onSuccess: (songs) =>
        setMade((previous) => ({
          id: (previous?.id ?? 0) + 1,
          key: JSON.stringify(request),
          form: snapshot,
          songs,
          requested: lengthOf(snapshot),
        })),
    });
  };

  // A link that says `auto` makes its mix once it arrives, so "Make a mix like this" shows the mix.
  const autoRan = useRef(false);
  useEffect(() => {
    if (params.get("auto") !== "1" || autoRan.current || !request || indexWaiting) return;
    autoRan.current = true;
    make();
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        next.delete("auto");
        return next;
      },
      { replace: true, preventScrollReset: true },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, request, indexWaiting]);

  const picked = (id: string | undefined) => (id ? name(id) : undefined);
  const lengthMax = useMood ? MOOD_MIX_MAX_LENGTH : MIX_MAX_LENGTH;
  const results: ListSong[] =
    made?.songs.map((song) => ({
      fileId: song.fileId,
      title: song.title,
      artist: song.artist,
      note: song.score == null ? undefined : matchNote(song.score),
    })) ?? [];
  const madeTitle = (id: string) => name(id).title;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start">
      <Card>
        <h2 className="text-lg font-semibold">Start from</h2>
        <div role="group" aria-label="Start from" className="mt-3 grid grid-cols-2 gap-2">
          {MIX_STARTS.map((start: MixStart) => (
            <button
              key={start}
              type="button"
              aria-pressed={form.start === start}
              onClick={() => change({ start })}
              className="flex min-h-14 flex-col items-start rounded-lg bg-raised px-3 py-2 text-left transition-colors duration-fast hover:bg-hover aria-pressed:outline aria-pressed:outline-2 aria-pressed:outline-accent"
            >
              <b className="text-sm">{MIX_START_LABELS[start].name}</b>
              <span className="text-xs text-muted">{MIX_START_LABELS[start].help}</span>
            </button>
          ))}
        </div>

        <div className="mt-4 flex flex-col gap-4">
          {form.start === "song" && (
            <>
              <SongPicker
                label="Find a song"
                closeOnPick
                pickedPrefix="Picked: "
                picked={picked(form.song)}
                onPick={(song) => {
                  remember(song);
                  change({ song: song.fileId });
                }}
                none="No song picked yet."
              />
              <div>
                <p className="mb-2 text-sm text-muted">Keep to one mood</p>
                <MoodChips label="Keep to one mood" any value={form.mood} onChange={(mood) => change({ mood })} />
                {needsIndex && <p className="mt-2 text-sm text-muted">{MIX_MOOD_NOTE}</p>}
                {needsIndex &&
                  moodStatus.data &&
                  !(moodStatus.data.ready && !moodStatus.data.building && !moodStatus.data.error) && (
                    <div className="mt-2 flex flex-col gap-1">
                      <IndexState name="mood mix index" status={moodStatus.data} />
                      <Link className="text-sm text-accent hover:underline" to="/settings?section=indexes">
                        Rebuild indexes in Settings
                      </Link>
                    </div>
                  )}
              </div>
            </>
          )}
          {form.start === "mood" && (
            <div>
              <MoodChips label="Which mood" value={form.mood} onChange={(mood) => change({ mood })} />
              <p className="mt-2 text-sm text-muted">{MIX_MOOD_START_NOTE}</p>
            </div>
          )}
          {form.start === "path" && (
            <div className="grid gap-4 sm:grid-cols-2">
              <SongPicker
                label="Find a start song"
                closeOnPick
                pickedPrefix="Picked: "
                picked={picked(form.song)}
                onPick={(song) => {
                  remember(song);
                  change({ song: song.fileId });
                }}
              />
              <SongPicker
                label="Find an end song"
                closeOnPick
                pickedPrefix="Picked: "
                picked={picked(form.end)}
                onPick={(song) => {
                  remember(song);
                  change({ end: song.fileId });
                }}
              />
            </div>
          )}
          {form.start === "blend" && (
            <div className="grid gap-6 sm:grid-cols-2">
              <BlendSide
                title="More like these"
                label="Find a song to add"
                songs={form.plus.map(name)}
                otherSide={form.minus.map(name)}
                onAdd={(song) => {
                  remember(song);
                  change({ plus: [...form.plus, song.fileId] });
                }}
                onRemove={(id) => change({ plus: form.plus.filter((one) => one !== id) })}
              />
              <BlendSide
                title="Less like these"
                label="Find a song to subtract"
                songs={form.minus.map(name)}
                otherSide={form.plus.map(name)}
                onAdd={(song) => {
                  remember(song);
                  change({ minus: [...form.minus, song.fileId] });
                }}
                onRemove={(id) => change({ minus: form.minus.filter((one) => one !== id) })}
              />
            </div>
          )}

          <Label text={`Songs in the mix (${form.start === "path" ? 3 : 1} to ${lengthMax})`}>
            <Input
              className="w-32"
              type="number"
              min={form.start === "path" ? 3 : 1}
              max={lengthMax}
              value={form.length}
              aria-invalid={lengthIssue !== undefined}
              onChange={(event) => change({ length: event.target.value })}
            />
          </Label>
          <div className="flex flex-wrap gap-4">
            <SeasonalChoice value={form.seasonal} onChange={(seasonal) => change({ seasonal })} />
          </div>
        </div>

        <div className="mt-4 flex items-center gap-3">
          <Button
            tone="primary"
            className="shrink-0"
            disabled={Boolean(problem) || indexWaiting || mix.isPending}
            onClick={make}
          >
            {mix.isPending ? "Mixing…" : "Make mix"}
          </Button>
          {hint && <p className="min-w-0 text-sm text-muted">{hint}</p>}
          {indexWaiting && <p className="min-w-0 text-sm text-muted">The mood mix index is not ready yet.</p>}
        </div>
        <Explain id="playlists.make-mix" title="How does it work?">
          {MAKE_MIX_HOW}
          <p className="mt-2">{SONG_MIX_SEASONAL}</p>
        </Explain>
        <Advanced id="playlists.make-mix" title="Mix options">
          <div className="flex flex-wrap gap-4">
            <Label text="Sound model">
              <Select
                className="w-40"
                value={form.model}
                disabled={useMood}
                onChange={(event) => change({ model: event.target.value })}
              >
                <option value="">Default ({backbones.data?.default ?? "…"})</option>
                {backbones.data?.backbones.map((b) => (
                  <option key={b.backbone_id} value={b.backbone_id}>
                    {b.backbone_id} ({b.songs} songs)
                  </option>
                ))}
              </Select>
            </Label>
          </div>
          <p className="mt-3 text-sm text-muted">{SONG_MIX_BACKBONE}</p>
          {form.start === "blend" && (
            <div className="mt-4 grid gap-6 sm:grid-cols-2">
              <BlendSide
                title="Weights: added"
                label=""
                songs={form.plus.map(name)}
                showPicker={false}
                weights={weights}
                onWeight={(id, value) => setWeights((current) => ({ ...current, [id]: value }))}
                onRemove={(id) => change({ plus: form.plus.filter((one) => one !== id) })}
              />
              <BlendSide
                title="Weights: subtracted"
                label=""
                songs={form.minus.map(name)}
                showPicker={false}
                weights={weights}
                onWeight={(id, value) => setWeights((current) => ({ ...current, [id]: value }))}
                onRemove={(id) => change({ minus: form.minus.filter((one) => one !== id) })}
              />
              <p className="text-sm text-muted sm:col-span-2">{ALCHEMY_ADVANCED}</p>
            </div>
          )}
        </Advanced>
        {mix.isError && (
          <Status kind="error" className="mt-2">
            {mix.error.message}
          </Status>
        )}
      </Card>

      <Card aria-live="polite" aria-label="Your mix">
        <h2 className="text-lg font-semibold">
          {made ? songCountLabel(made.songs.length, made.requested) : "Your mix"}
        </h2>
        {!made && <p className="mt-1 text-muted">Pick what to start from, then press Make mix.</p>}
        {made && (
          <>
            {stale && <p className="mt-1 text-sm text-muted">{MIX_FORM_CHANGED}</p>}
            {made.form.start === "path" && made.form.song && made.form.end && (
              <p className="mt-1 text-muted">{`${madeTitle(made.form.song)} to ${madeTitle(made.form.end)}`}</p>
            )}
            {made.songs.length === 0 ? (
              <Status kind="empty" className="mt-2">
                {made.form.start === "mood"
                  ? "No songs carry this mood. Choose another one."
                  : made.form.start === "song" && made.form.mood
                    ? "No other songs carry this mood. Choose Any, or another song."
                    : "No songs came back."}
              </Status>
            ) : (
              <div className="mt-3">
                <SongList songs={results} label="Songs in your mix" />
                <DownloadPlaylist
                  key={made.id}
                  fileIds={made.songs.flatMap((song) => (song.fileId ? [song.fileId] : []))}
                  defaultName={mixName(made.form, madeTitle)}
                />
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
