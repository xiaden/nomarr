/**
 * Explanation copy for Explore. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

import { formatCount } from "@/lib/format";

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

export const TEXT_SEARCH_INTRO: ReactNode = (
  <>
    Describe the music you want in your own words, such as <i>rainy late-night jazz</i> or{" "}
    <i>upbeat guitar for a long drive</i>. Nomarr lists the songs in your library that sound the closest to that.
  </>
);

export const TEXT_SEARCH_HOW: ReactNode = (
  <>
    One model reads your words, and the same model listened to each song once and kept a short list of numbers for how
    it sounds. A song matches when its numbers lie close to the numbers of your words. The match is made on sound alone,
    not on titles or tags, and it can be wrong: it knows moods and styles better than names, instruments or languages,
    and a short plain description usually works better than a long one. The score is that closeness, from 1 for a
    perfect match down to 0 for unrelated.
  </>
);

export const TEXT_SEARCH_NEEDS_MODEL: ReactNode = (
  <>
    Search by description needs the vibe model, and this install doesn&rsquo;t include it. The image build adds it; see
    the licences in Settings.
  </>
);

export const TEXT_SEARCH_VECTORS: ReactNode = (
  <>
    Each song needs its numbers made once. A song Nomarr analyses gets its numbers during the analysis. For songs
    analysed earlier the work is long and runs in the background, and it starts only after you press Build once. From
    then on Nomarr keeps it up to date by itself, also after a restart. It waits while songs are being analysed, and
    goes on when the analysis is done. While it works the search can only find the songs done so far. Stop ends it after
    the song it is on, and nothing starts again until you press Build. It never changes your files or tags.
  </>
);

/** A run that waits for the analysis of new songs to finish: no work is going on, so no spinner; the progress so far. */
export const textSearchWaitingForAnalysis = (done: number, total: number): string =>
  `Waiting for the analysis of new songs to finish; ${formatCount(done)} of ${formatCount(total)} song vectors made.`;

/** Shown while nothing was started yet and songs lack a vector; it asks for Build and promises no duration. */
export const textSearchNotStarted = (missing: number): string =>
  `${missing} ${missing === 1 ? "song is" : "songs are"} not prepared for this search yet. Nomarr does not start this by itself: it is long background work, so press Build to begin.`;

/** Under the search box when nothing is making vectors and only some songs have one, so results cover part of the library. */
export const textSearchPartial = (withVector: number, missing: number): string =>
  `Results cover only part of the library: ${formatCount(withVector)} of ${formatCount(withVector + missing)} songs have a vector.`;

/** Shown when a person stopped the making of song vectors and none are ready yet. */
export const textSearchStoppedNone = (missing: number): string =>
  `The making of song vectors was stopped. ${missing} songs still have no vector. Build continues it.`;

/** Shown in the Song vectors panel after a person stopped the making of vectors. */
export const textSearchStoppedPanel = (missing: number): string =>
  `The making of song vectors was stopped. ${missing} songs are still missing. Build continues it.`;

export const TEXT_SEARCH_NO_ANALYSED =
  "No song can be found yet: no song has been analysed. Nomarr makes the song vectors once songs are analysed.";

export const TEXT_SEARCH_ABOUT_TO_START = "No song can be found yet; Nomarr is about to start making the song vectors.";

export const textSearchFailed = (error: string): string => `Making the song vectors failed: ${error}`;

export const TEXT_SEARCH_RETRY_WAITING = "Nomarr tries again on its own.";

export const TEXT_SEARCH_GAVE_UP = "Nomarr gave up retrying.";

/** Songs whose file could not be read; they are not counted as missing: an automatic run tries them again after a day, and Build at once. */
export const textSearchUnreadable = (unreadable: number): string =>
  `${unreadable} ${unreadable === 1 ? "song" : "songs"} could not be read; Build tries ${unreadable === 1 ? "it" : "them"} again.`;

/** Some songs still lack a vector and an automatic run will make them (only after a person pressed Build). */
export const textSearchUpdatesByItself = (missing: number): string =>
  `${missing} ${missing === 1 ? "song has" : "songs have"} no vector yet; Nomarr makes them by itself.`;

/** Which search the results on screen belong to. */
export const textSearchResultsFor = (query: string, mood: string | null): string =>
  mood ? `Results for “${query}”, only ${mood} songs` : `Results for “${query}”`;

export const TEXT_SEARCH_FORM_CHANGED = "The words or filters changed. Press Search to update these results.";

/** One plain line when a mood filter left fewer songs than were asked for. */
export const textSearchFewerForMood = (found: number, limit: number, mood: string): string =>
  `Only ${found} songs came back, fewer than the ${limit} asked for: few songs match this search and are ${mood}. Remove the mood filter to see more.`;
