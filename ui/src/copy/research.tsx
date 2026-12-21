/**
 * Explanation copy for Research. Drafted from the code and the calibration docs;
 * awaiting the user's review.
 */
import type { ReactNode } from "react";

export const RESEARCH_INTRO: ReactNode = (
  <>
    The workbench behind the moods. Everything Nomarr decides comes from numbers you can look at here: what each model
    head scored, how calibration rescales those scores, how songs sit in embedding space, and which tags turn up
    together.
  </>
);

export const CLEAR_RESEARCH_BODY: ReactNode = (
  <>
    Deletes every Compare, Duels and Moods experiment: the votes, the results and the history. Your library, its tags
    and Curate's kept results are not touched. This can't be undone.
  </>
);

export const CALIBRATION_HOW: ReactNode = (
  <>
    Each classification head outputs a raw score per label. Raw scores are not confidences, and every head spreads them
    differently, so a 0.6 from one head can't be compared with a 0.6 from another. Calibration looks at how a head's
    scores spread across your whole library and maps them onto a common scale: the 5th percentile (p5) becomes 0 and the
    95th (p95) becomes 1. Mood tiers are then decided on that comparable scale.
  </>
);

export const HISTOGRAM_HOW: ReactNode = (
  <>
    Each chart is the spread of one label's raw scores across your songs. The shaded band runs from p5 to p95 — the
    range calibration stretches to fill 0–1. A narrow band means the head barely varies on your music; a band hugging
    one end means most songs score alike.
  </>
);

export const NO_HISTOGRAM: ReactNode = (
  <>
    No song scores were counted for this label, so calibration is the identity: p5 is 0, p95 is 1, and calibrated scores
    equal raw ones.
  </>
);

export const MOOD_CHANGES_HOW: ReactNode = (
  <>
    When calibration is applied, every song's moods are re-decided on the new scale. This compares how many songs held
    each mood before and after the last apply.
  </>
);

export const VECTORS_HOW: ReactNode = (
  <>
    A backbone turns each song into an embedding: a long list of numbers where similar-sounding songs land close
    together. Nomarr keeps one per backbone. New embeddings arrive in the <b>hot</b> store; <b>promote</b> moves them
    into the <b>cold</b> store, which has a search index (HNSW) so “similar tracks” stays fast. <b>Rebuild index</b>{" "}
    recreates that index from scratch — useful after a large import.
  </>
);

export const RELATIONS_HOW: ReactNode = (
  <>
    Each cell counts songs that carry both tags. Use it to see which moods your genres lean towards, or to sanity-check
    the models: if every metal song came out “Relaxed”, something is off.
  </>
);

export const MOOD_PAIRS_HOW: ReactNode = (
  <>
    Read across a row: of the songs with that mood, the share that also have the mood in each column. It isn't symmetric
    — most “Party-like” songs may be “Easy dancing” without most “Easy dancing” songs being party-like.
  </>
);

export const MODELS_HOW: ReactNode = (
  <>
    A model is a backbone (which listens to the audio and produces embeddings) plus heads (small classifiers that read
    an embedding and score labels such as Happy / Not happy). Each head has outputs, one per label. A head is
    <b> configured</b> once all its outputs have labels Nomarr knows.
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
    Each head decides its own tiers. A label becomes <b>loose</b>, <b>regular</b> or <b>strict</b> once its calibrated
    score reaches that cut-off. How much the score varies across the song's sections caps the tier: a song that swings
    more than a cap allows can't reach that tier. The defaults are deliberately strict, set from one collection; tune a
    head when its moods look too sparse or too generous. Saving re-decides every song's moods from the stored analysis —
    no rescan.
  </>
);

export const SECTIONS_HOW: ReactNode = (
  <>
    Each song's embedding stream is cut into <b>sections</b>: a patch starts a new section when it is further than the
    threshold from the section so far. Lower cuts finer, higher cuts coarser. The defaults were measured on this
    library: they are where sections explain the most of a song's sound beyond random cuts, and where the music most
    often comes back to an earlier section (effnet 0.60, about 8–10 sections a song; musicnn 0.55, about 6–8). Nothing
    is re-analysed when you change them; they set how stored streams are cut when sections are used.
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
