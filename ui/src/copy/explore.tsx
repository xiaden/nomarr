/**
 * Explanation copy for Explore. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

import { formatCount } from "@/lib/format";

export const SEARCH_HELP: ReactNode = (
  <>
    Type to search titles, artists and albums. Narrow it with <code>a:</code> for an artist and <code>al:</code> for an
    album — <code>a:ajr al:neotheater</code> finds that album, and <code>a:ajr old</code> finds AJR songs with
    &ldquo;old&rdquo; in the title. Put several words in quotes: <code>a:&quot;two words&quot;</code>.
  </>
);

export const MOOD_TIERS: ReactNode = (
  <>
    Moods come in three tiers. A mood reaches <b>strict</b>, <b>regular</b> or <b>loose</b> when its calibrated score is
    at or above that cut-off of its own label, so a mood in strict is also in regular and loose.
  </>
);

export const MOOD_WHY: ReactNode = (
  <>
    Each row is one label of a head: a small model that scores one quality from the song's embedding. <b>Raw</b> is the
    head's own score, on its own scale. <b>Calibrated</b> places it on the scale shared by every head, set from a broad
    collection of songs, and that calibrated score decides the tier. <b>Cut-offs</b> are this label's own loose, regular
    and strict values: a calibrated score at or above one reaches that tier. A score that clears a cut-off can still get
    no tier when the other label of the same head is stronger; only the stronger one is written. Each head decides by
    itself, so a song can carry two different moods, such as Happy and Sad.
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

/** Under the tier switch of the mood chart: what the picked tier counts. */
export const TIER_COUNTS = {
  strict: "Counts a mood only where it is strongest.",
  regular: "Counts the strong and the clear moods of each song.",
  loose: "Counts every mood a song has, also the faint ones.",
} as const;

/** How to read the mood chart; follows the line of the picked tier. */
export const MOOD_BARS =
  "Each bar is your whole library: songs with the mood on the right, with its opposite on the left, and neither in between.";

export const RELATIONS_HOW: ReactNode = (
  <>
    Each cell counts songs that carry both tags. Use it to see which moods your genres lean towards, or to sanity-check
    the models: if every metal song came out “Relaxed”, something is off.
  </>
);

export const MOOD_PAIRS_HOW: ReactNode = (
  <>
    Read across a row: of the songs with that mood, the share that also have the mood in each column. It isn't symmetric
    — most “Party-like” songs may be “Happy” without most “Happy” songs being party-like.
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
  <>
    Every analysed song is a dot. Dots that sit close together sound alike. Look shows one song at a time; Area and Line
    turn part of the map into a playlist.
  </>
);

export const MAP_LOOK_HELP = "Tap a dot to see the song. Drag to move, scroll or use the buttons to zoom.";

export const MAP_AREA_HELP =
  "Drag a box over part of the map. You get the songs inside it, and a playlist spread across them.";

export const MAP_LINE_HELP =
  "Drag from one place to another, or tap where the playlist should start and then where it should end.";

/** Read out by screen readers for the focused map: the keyboard does what the pointer does. */
export const MAP_KEYS =
  "Arrow keys move the map in Look, or a cross in Area and Line (hold Shift for bigger steps). Plus and minus zoom, 0 shows the whole map. In Area and Line, Enter sets a corner or an end and Escape clears.";

export const AREA_NONE = "Drag a bigger box, or start where there are dots.";

/** How many songs a box holds, how many the playlist takes, and what most of them are. */
export const areaTaken = (holds: number, taken: number, family?: string): string =>
  `${family ? `Mostly ${family}. ` : ""}${
    taken < holds
      ? `The playlist takes ${formatCount(taken)}, spread across the area.`
      : "The playlist takes all of them."
  }`;

export const lineTrip = (from: string, to: string): string => `From ${from} to ${to}, following your line.`;

export const mapListCap = (max: number): string => `A playlist file holds at most ${formatCount(max)} songs.`;

/** On Home before the map exists: what the dots will be, and how many songs it takes. */
export const LIVE_MAP_EMPTY = (needed: number): string =>
  `Each song becomes a dot when Nomarr has listened to it. Songs that sound alike land close together. The map appears a few minutes after the first ${needed} songs are analysed, and grows from there.`;

/** Under Home's map: how many songs, what is new, and what is going on. */
export const liveMapCaption = (songs: number, fresh: number, running: string): string => {
  const base = `${formatCount(songs)} songs. Close together means they sound alike; the colour is the strongest mood.`;
  const arrived =
    fresh > 0 ? ` ${formatCount(fresh)} just arrived and show brighter. The others stay where they are.` : "";
  const busy = running === "place" ? " Placing new songs on the map." : running ? " Drawing the map again." : "";
  return base + arrived + busy;
};

export const MAP_STALE = "The map was drawn again while you worked. Pick the place again.";

export const LIBRARY_MAP_WHY: ReactNode = (
  <>
    Nomarr listened to each song and noted how it sounds. The map puts songs that sound alike close together, using the
    sound only: not the artist, the genre or the moods. <b>Close together means similar; far apart says less.</b> A flat
    map cannot keep every distance between thousands of songs, so two songs that sound alike can still sit apart, and a
    crowded spot can hold more than one sound. The directions mean nothing: up is not louder, right is not faster. New
    songs are placed by themselves, and the whole map is drawn again when enough of the library has changed.
  </>
);

export const LIBRARY_MAP_COLOUR: ReactNode = (
  <>
    <b>Colour by strongest mood</b> gives each song the mood it has most of compared with the rest of your library:
    happy, party-like, aggressive, sad or relaxed. The more pronounced the mood, the brighter the dot. Tap a mood under
    the map to see only its songs. <b>Colour by genre family</b> groups the genre tags in your files (the family list is
    in Settings), so a patch of one colour is where that genre mostly sits. <b>Colour by a mood</b> lights up the songs
    that carry it: the stronger the mood, the brighter the dot. The other songs fade into the background.
  </>
);

/** Under the map, before the link to the redraw in Settings. */
export const MAP_LOOKS_WRONG = "Does the map look wrong?";
export const MAP_REDRAW_LINK = "Draw it again in Settings";

export const LIBRARY_MAP_BUILD: ReactNode = (
  <>
    The map is built from the stored embeddings of one backbone, with no models running, and kept in the database. It
    builds itself when it is missing, places songs analysed later without moving the others, and rebuilds once about a
    tenth of the library has been added or removed since the last build.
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
    and a short plain description usually works better than a long one. Songs that are mostly spoken, such as skits and
    voicemails, are left out unless your words ask for them (skit, spoken word, stand-up, voicemail), and a skit with
    music in it can still get through. The score is that closeness, from 1 for a perfect match down to 0 for unrelated.
  </>
);

export const TEXT_SEARCH_NEEDS_MODEL: ReactNode = (
  <>
    Search by description needs the vibe model, and this install doesn&rsquo;t include it. The image build adds it; see
    the licences in Settings.
  </>
);

/** Under the search box while no song can be found yet. Home has the progress and the controls. */
export const TEXT_SEARCH_NOT_READY = "No song can be found by description yet. Nomarr is preparing them.";

/** Under the search box when only some songs have a vector, so results cover part of the library. */
export const textSearchPartial = (withVector: number, missing: number): string =>
  `Results cover only part of the library: ${formatCount(withVector)} of ${formatCount(withVector + missing)} songs can be found by description.`;

/** The link text after either sentence above; it goes to Prepare search on Home. */
export const TEXT_SEARCH_HOME_LINK = "See Prepare search on Home";

/** Which search the results on screen belong to. */
export const textSearchResultsFor = (query: string, mood: string | null): string =>
  mood ? `Results for “${query}”, only ${mood} songs` : `Results for “${query}”`;

export const TEXT_SEARCH_FORM_CHANGED = "The words or filters changed. Press Search to update these results.";

/** One plain line when a mood filter left fewer songs than were asked for. */
export const textSearchFewerForMood = (found: number, limit: number, mood: string): string =>
  `Only ${found} songs came back, fewer than the ${limit} asked for: few songs match this search and are ${mood}. Remove the mood filter to see more.`;
