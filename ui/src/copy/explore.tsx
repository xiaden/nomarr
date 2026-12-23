/**
 * Explanation copy for Explore. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

export const SEARCH_HELP: ReactNode = (
  <>
    Type to search titles, artists and albums. Narrow it with <code>a:</code> for an artist and <code>al:</code> for an
    album — <code>a:ajr al:neotheater</code> finds that album, and <code>a:ajr old</code> finds AJR songs with
    &ldquo;old&rdquo; in the title.
  </>
);

export const MOOD_TIERS: ReactNode = (
  <>
    Moods come in three tiers. <b>Strict</b> holds the moods with the highest calibrated scores, <b>regular</b> adds the
    next band, and <b>loose</b> adds the rest that clear the bar, so a mood in strict is also in regular and loose.
  </>
);

export const MOOD_WHY: ReactNode = (
  <>
    Each row is one head: a small model that scores one quality from the song's embedding. <b>Raw</b> is the head's own
    score, on its own scale. <b>Calibrated</b> places it on the scale shared by every head, built from your whole
    library, and that calibrated score decides the tier. <b>Cut-offs</b> are the head's loose, regular and strict
    thresholds: a calibrated score at or above one reaches that tier. A score that clears a cut-off can still get no
    tier when the head varies too much along the song or its opposite mood reaches the same tier; then neither is
    written.
  </>
);

export const SIMILAR_WHY: ReactNode = (
  <>
    Every song has an embedding: a long list of numbers a backbone model produces from the sound. Songs whose embeddings
    point in nearly the same direction sound alike to that model. The score is that closeness (cosine similarity), from
    1 for identical down to 0 for unrelated. The chips show moods and genres the two songs share — they're a hint at
    why, not the reason: similarity comes from the sound, not the tags.
  </>
);

export const BACKBONES: ReactNode = (
  <>
    Each backbone hears music differently. <b>effnet</b> (Discogs EffNet) was trained on a large catalogue of releases
    and styles; <b>musicnn</b> (MusiCNN) was trained on listener tags from the Million Song Dataset. Comparing their
    answers for the same song is a good way to see what each one listens for.
  </>
);

export const INSIGHTS: ReactNode = (
  <>
    These charts count what's in your library: how many songs carry each mood in the tier you pick (strict songs are
    also in regular and loose), which genres your files are tagged with, and which years they come from. Genres and
    years come from your files' own tags; moods come from Nomarr.
  </>
);

export const MUSICBRAINZ_IDS: ReactNode = (
  <>
    These identifiers come from the file's own tags (taggers such as MusicBrainz Picard write them). Nomarr only reads
    them; it never looks them up or changes them. Each links to its page on musicbrainz.org, which opens in a new tab. A
    matching <b>recording</b> ID is the strongest sign that two files are the same recording.
  </>
);

export const LIBRARY_MAP_INTRO: ReactNode = (
  <>Every analysed song is a dot. Dots that sit close together sound alike. Scroll to zoom, drag to move.</>
);

export const LIBRARY_MAP_WHY: ReactNode = (
  <>
    Each song has an embedding: a long list of numbers a backbone model produces from the sound. The map flattens those
    lists onto a plane so that songs with similar embeddings land near each other. <b>Distances are approximate</b>: a
    flat sheet cannot keep every distance between thousands of songs, so two songs that sound alike can still sit apart,
    and a crowded area may hide several sounds in one place. Colours come from your tags and moods, not from the layout:
    the layout uses only the sound. New songs are placed by themselves; when enough of the library has changed the whole
    map is rebuilt.
  </>
);

export const LIBRARY_MAP_COLOUR: ReactNode = (
  <>
    <b>Genre family</b> groups each song's genre tags the way genre mixes do (the family list is in Settings). A mood
    colours every song that carries it: the stronger the tier (loose, regular, strict) the brighter the dot, and songs
    without that mood fade into the background.
  </>
);

export const LIBRARY_MAP_BUILD: ReactNode = (
  <>
    The map is built from the stored embeddings of one backbone, with no models running, and kept in the database. It
    builds itself when it is missing, places songs analysed later without moving the others, and rebuilds once about a
    tenth of the library has been added or removed since the last build. Change the settings here only to compare
    layouts; the defaults suit most libraries.
  </>
);
