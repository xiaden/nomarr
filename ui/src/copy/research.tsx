/**
 * Explanation copy for Research. Drafted from the code and the calibration docs;
 * awaiting the user's review.
 */
import type { ReactNode } from "react";

/** What each landing row says, and where it opens. Cut-offs is Expert only, as in the mock-up. */
export interface ResearchRow {
  tab: string;
  title: string;
  help: string;
  expert?: boolean;
}
export const RESEARCH_GROUPS: { title: string; rows: ResearchRow[] }[] = [
  {
    title: "Experiments",
    rows: [
      { tab: "compare", title: "Compare", help: "Listen to two answers and vote without knowing which is which." },
      { tab: "duels", title: "Duels", help: "Which song fits better?" },
      { tab: "moods", title: "Moods", help: "Votes on what a mood sounds like." },
    ],
  },
  {
    title: "Under the hood",
    rows: [
      {
        tab: "calibration",
        title: "Score charts",
        help: "How each model spreads its scores, and the limits they are scaled between.",
      },
      {
        tab: "thresholds",
        title: "Cut-offs",
        help: "Set the strict, regular and loose limits by hand.",
        expert: true,
      },
      { tab: "models", title: "Models", help: "What each model listens for, and its labels." },
      { tab: "inspect", title: "Inspect a song", help: "Every tag and score of one song." },
    ],
  },
];

export const NEEDS_INDEX = (name: string): string =>
  `The ${name} is not built yet. Build it under Indexes in Settings, then come back.`;

/** Under the landing's lists; the link to the control follows. */
export const CLEAR_RESEARCH_NOTE = "To remove every vote and experiment, use Clear research data in";

export const CALIBRATION_MOVED = "Update moods is on Home, under Analyse.";

export const CLEAR_RESEARCH_BODY: ReactNode = (
  <>
    Deletes every Compare, Duels and Moods experiment: the votes, the results and the history. Your library, its tags
    and Curate's kept results are not touched. This can't be undone.
  </>
);

export const CALIBRATION_HOW: ReactNode = (
  <>
    Each classification head outputs a raw score per label. Raw scores are not confidences, and every head spreads them
    differently, so a 0.6 from one head can't be compared with a 0.6 from another. Nomarr ships a 5th and a 95th
    percentile for every label, measured once on a broad collection of songs, and maps scores onto a common scale: the
    5th percentile (p5) becomes 0 and the 95th (p95) becomes 1. Each label's tier is then decided on that comparable
    scale.
  </>
);

export const HISTOGRAM_HOW: ReactNode = (
  <>
    Each chart is the spread of one label's raw scores across the collection the limits were measured on. The shaded
    band runs from p5 to p95 — the range that is stretched to fill 0–1. A narrow band means the head barely varies; a
    band hugging one end means most songs score alike.
  </>
);

export const NO_HISTOGRAM: ReactNode = <>No song scores were counted for this label, so its chart is empty.</>;

export const MOOD_CHANGES_HOW: ReactNode = (
  <>
    When moods are updated, every song's moods are decided again from its stored scores. This compares how many songs
    held each mood before and after the last update.
  </>
);

export const MODELS_HOW: ReactNode = (
  <>
    A model is a backbone (which listens to the audio and produces embeddings) plus heads (small classifiers that read
    an embedding and score labels such as Happy / Not happy). Each head has outputs, one per label. A head is
    <b> configured</b> once all its outputs have labels Nomarr knows. Heads you add yourself get no moods and no scores,
    because Nomarr ships limits only for its own heads.
  </>
);

export const INSPECT_HOW: ReactNode = (
  <>
    Every tag Nomarr holds for one song, exactly as stored. Tags starting <code>nom:</code> are Nomarr's own; the rest
    came from your files (and any Curate edits).
  </>
);

export const THRESHOLDS_HOW: ReactNode = (
  <>
    Each label has its own three cut-offs on the calibrated scale, and a label becomes <b>loose</b>, <b>regular</b> or{" "}
    <b>strict</b> once its calibrated score is at or above that cut-off. Nothing else limits it: how much the score
    varies along the song does not matter. The shipped cut-offs come from the songs whose calibrated score is 0.5 or
    more: <b>strict</b> is the top of the scale, <b>regular</b> the middle of the scores between 0.5 and strict, and{" "}
    <b>loose</b> the middle of those below regular. Each head decides by itself, so a song may carry two different
    moods, such as Happy and Sad; only when both labels of one head reach a tier is the stronger one kept. Change a
    label's cut-offs when its moods look too sparse or too generous. Saving re-decides every song's moods from the
    stored analysis — no rescan.
  </>
);

export const COMPARE_HOW: ReactNode = (
  <>
    Each pair starts from a random song. Both playlists are built the same way — the seed left out, each recording once,
    the same length — except for one thing: one ranks songs by the whole-song embedding Nomarr uses today, the other by{" "}
    <b>sections</b>, matching each part of the seed to the closest parts of other songs. Which is A and which is B
    changes at random, and you are not told. Listen, then pick the playlist that fits the seed better. The tally stays
    hidden until you reach the number of votes you set at the start, so early results can't steer you. Revealing early
    shows it, but ends the experiment.
  </>
);

export const DUELS_HOW: ReactNode = (
  <>
    Each duel starts from a random song. Both methods rank the whole library against it: the whole-song embedding Nomarr
    uses today, and <b>sections</b>, which matches each part of the seed to the closest parts of other songs. Each
    method gives one song the other doesn't rate. In some duels that is its best song outside the other's top 100; in
    others, the song in its top 25 the other ranks lowest, where they disagree most. Which kind a duel is, and which
    pick is A or B, is random and you are not told. Answer two questions: which sounds closer to the seed, and which you
    would rather hear next. Pick "Both fit" or "Neither fits" when neither wins. Each question gets its own tally,
    hidden until you reach the number of duels you set at the start. Skipped duels don't count. Revealing early shows
    the tally, but ends the experiment.
  </>
);

export const MOODS_HOW: ReactNode = (
  <>
    Each duel asks one question about a mood. <b>Mood alone</b> duels ask which song fits a happy (or sad, aggressive…)
    playlist better. One song is the mood's pick when the mood is read over the whole song, as Nomarr's mood tags do;
    the other is its pick when the mood is read section by section, as the share does (how much of the song is in the
    mood). <b>Mood from a seed</b> duels give you a song in that mood and ask which fits a playlist of that mood built
    from it: one pick has the closest overall mood to the seed, the other the closest mood section by section. Which
    pick is which, and whether it is a close call or a wide disagreement, is random and hidden. Answer A, B, "Both fit"
    or "Neither fits". The tally stays hidden until you reach the number of duels you set at the start.
  </>
);
