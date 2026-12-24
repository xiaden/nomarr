/**
 * The Make a mix form as a pure value: read from and written to the address (so a link can fill it in), checked
 * against the API's bounds, and turned into the one request each kind of start needs.
 */
import type { components } from "@/lib/api-schema";
import {
  ALCHEMY_MAX_SEEDS,
  MIX_MAX_LENGTH,
  PATH_MIN_LENGTH,
  SEASONAL_DEFAULT,
  type SeasonalChoice,
  clampWeight,
  lengthProblem,
} from "@/lib/songMix";

export type Mood = components["schemas"]["MoodMixStatus"]["moods"][number];
type MoodRequest = components["schemas"]["nomarr__interfaces__api__types__mood_mix_types__MoodMixRequest"];
type PathRequest = components["schemas"]["SongPathRequest"];
type AlchemyRequest = components["schemas"]["SongAlchemyRequest"];

/** The longest mix a mood can make (nomarr/interfaces/api/types/mood_mix_types.py). */
export const MOOD_MIX_MAX_LENGTH = 100;
export const MIX_DEFAULT_LENGTH = 25;

/** What a mix starts from. */
export type MixStart = "song" | "mood" | "path" | "blend";
export const MIX_STARTS: readonly MixStart[] = ["song", "mood", "path", "blend"];

export interface MixForm {
  start: MixStart;
  song?: string;
  end?: string;
  plus: string[];
  minus: string[];
  /** The mood a mix starts from, or the one a song's mix is kept to; "" for any. */
  mood: Mood | "";
  /** Typed, so a half-typed number is not corrected under the person's fingers. */
  length: string;
  seasonal: SeasonalChoice;
  /** A sound model's id; "" for the default. */
  model: string;
}

export const MOODS: readonly Mood[] = ["happy", "sad", "aggressive", "relaxed", "party", "danceable"];

export const EMPTY_FORM: MixForm = {
  start: "song",
  plus: [],
  minus: [],
  mood: "",
  length: String(MIX_DEFAULT_LENGTH),
  seasonal: SEASONAL_DEFAULT,
  model: "",
};

const list = (value: string | null) => (value ? value.split(",").filter(Boolean) : []);

export function parseMixParams(params: URLSearchParams): MixForm {
  const start = params.get("start");
  const mood = params.get("mood");
  const seasonal = params.get("seasonal");
  return {
    start: MIX_STARTS.includes(start as MixStart) ? (start as MixStart) : EMPTY_FORM.start,
    song: params.get("song") ?? undefined,
    end: params.get("end") ?? undefined,
    plus: list(params.get("plus")).slice(0, ALCHEMY_MAX_SEEDS),
    minus: list(params.get("minus")).slice(0, ALCHEMY_MAX_SEEDS),
    mood: MOODS.includes(mood as Mood) ? (mood as Mood) : "",
    length: params.get("len") ?? EMPTY_FORM.length,
    seasonal: seasonal === "include" || seasonal === "exclude" ? seasonal : SEASONAL_DEFAULT,
    model: params.get("model") ?? "",
  };
}

/** The address's other parameters (the tab, say) are kept; the form's own are replaced, defaults left out. */
export function writeMixParams(current: URLSearchParams, form: MixForm): URLSearchParams {
  const out = new URLSearchParams(current);
  const set = (key: string, value: string | undefined) => (value ? out.set(key, value) : out.delete(key));
  set("start", form.start === EMPTY_FORM.start ? undefined : form.start);
  set("song", form.song);
  set("end", form.end);
  set("plus", form.plus.join(","));
  set("minus", form.minus.join(","));
  set("mood", form.mood);
  set("len", form.length === EMPTY_FORM.length ? undefined : form.length);
  set("seasonal", form.seasonal === SEASONAL_DEFAULT ? undefined : form.seasonal);
  set("model", form.model);
  return out;
}

export const lengthOf = (form: MixForm) => Math.round(Number(form.length));

/** What is missing or out of bounds before this form can make a mix, or nothing when it can. */
export function mixProblem(form: MixForm): string | undefined {
  const length = lengthOf(form);
  if (form.start === "song") {
    if (!form.song) return "Pick a song to make a mix.";
    return form.mood
      ? lengthProblem(length, 1, MOOD_MIX_MAX_LENGTH, "A mix with a mood")
      : lengthProblem(length, 1, MIX_MAX_LENGTH, "The mix length");
  }
  if (form.start === "mood") {
    if (!form.mood) return "Pick a mood to make a mix.";
    return lengthProblem(length, 1, MOOD_MIX_MAX_LENGTH, "A mix with a mood");
  }
  if (form.start === "path") {
    if (!form.song) return "Pick a start song to make a path.";
    if (!form.end) return "Pick an end song to make a path.";
    if (form.song === form.end) return "Pick two different songs.";
    return lengthProblem(length, PATH_MIN_LENGTH, MIX_MAX_LENGTH, "The path length");
  }
  if (form.plus.length === 0) return "Pick at least one song to add to make a mix.";
  return lengthProblem(length, 1, MIX_MAX_LENGTH, "The mix length");
}

/** The one request this form makes: the mood mix for a mood or a song with one, the path for two songs, else the alchemy. */
export type MixRequest =
  { kind: "mood"; body: MoodRequest } | { kind: "path"; body: PathRequest } | { kind: "alchemy"; body: AlchemyRequest };

/** `weights` are the typed weights by song; a song without one counts 1. Call only when `mixProblem` is empty. */
export function mixRequest(form: MixForm, weights: Readonly<Record<string, string>> = {}): MixRequest {
  const count = lengthOf(form);
  const backbone = form.model || undefined;
  const weighted = (ids: string[]) => ids.map((id) => ({ file_id: id, weight: clampWeight(weights[id] ?? "1") }));
  if (form.start === "path") {
    return {
      kind: "path",
      body: {
        start_file_id: form.song!,
        end_file_id: form.end!,
        length: count,
        backbone_id: backbone,
        seasonal_songs: form.seasonal,
      },
    };
  }
  if (form.start === "mood") {
    return { kind: "mood", body: { mood: form.mood as Mood, count, seasonal_songs: form.seasonal } };
  }
  if (form.start === "song" && form.mood) {
    return {
      kind: "mood",
      body: { file_id: form.song!, mood: form.mood, count, seasonal_songs: form.seasonal },
    };
  }
  const add = form.start === "song" ? [form.song!] : form.plus;
  return {
    kind: "alchemy",
    body: {
      add: weighted(add),
      subtract: form.start === "song" ? [] : weighted(form.minus),
      count,
      backbone_id: backbone,
      seasonal_songs: form.seasonal,
    },
  };
}

/** The name a made list starts with. `title` names a song by its id. */
export function mixName(form: MixForm, title: (id: string) => string): string {
  if (form.start === "path") return `${title(form.song!)} to ${title(form.end!)}`.trim();
  if (form.start === "song") return form.mood ? `Like ${title(form.song!)}, ${form.mood}` : `Like ${title(form.song!)}`;
  if (form.start === "mood") return `${form.mood.charAt(0).toUpperCase()}${form.mood.slice(1)} mix`;
  return "My blend";
}
