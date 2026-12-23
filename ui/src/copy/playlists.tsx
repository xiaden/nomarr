/**
 * Explanation copy for Playlists. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

export const SMART_INTRO: ReactNode = (
  <>
    A smart playlist is a set of rules, not a fixed list: Navidrome re-evaluates it as your library changes, so new
    songs that match join it on their own. Build the rules here, check what matches, then save the playlist file into
    Navidrome's playlists folder.
  </>
);

export const SMART_HOW: ReactNode = (
  <>
    Each rule tests one tag. Text tags match with <i>contains</i> or <i>is</i>; numbers (year, BPM) compare with{" "}
    <i>above</i> and <i>below</i>. Mood rules use Nomarr's tiers: <code>mood strict</code> holds only each song's
    strongest moods, <code>mood loose</code> the widest set — pick the tier that suits how picky the playlist should be.
    &ldquo;All&rdquo; keeps songs that pass every rule; &ldquo;any&rdquo; keeps songs that pass at least one.
  </>
);

export const NSP: ReactNode = (
  <>
    Navidrome reads smart playlists from <code>.nsp</code> files (JSON rules) in its playlists folder. Download the file
    and drop it there; Navidrome picks it up on its next scan. Nomarr's tags need to be readable by Navidrome — the
    Navidrome tab has the configuration for that.
  </>
);

export const RAW_QUERY: ReactNode = (
  <>
    The rules become a query like <code>tag:nom:mood-regular contains Relaxed AND tag:year &gt; 2010</code>. Edit it
    directly for things the builder can't express, such as groups in parentheses:{" "}
    <code>(tag:genre contains rock OR tag:genre contains metal) AND tag:nom:mood-strict contains Aggressive</code>.
  </>
);

export const IMPORT_INTRO: ReactNode = (
  <>
    Paste a Spotify or Deezer playlist link and Nomarr finds each track in your library, then gives you an{" "}
    <code>.m3u</code> playlist of the ones you own. Matching tries the track's ISRC code first, then title and artist,
    allowing for small spelling differences.
  </>
);

export const IMPORT_MATCHES: ReactNode = (
  <>
    <b>Exact</b> matches agree on the ISRC or on title and artist. <b>Fuzzy</b> matches are close but not identical
    (&ldquo;Remastered&rdquo;, punctuation, featured artists). <b>Ambiguous</b> means several songs fit equally well;{" "}
    <b>not found</b> tracks aren't in your library.
  </>
);

export const NAVIDROME_INTRO: ReactNode = (
  <>
    Connecting Nomarr to Navidrome lets it trigger a Navidrome rescan after tags are written, and lets the Navidrome
    plugin ask Nomarr for similar tracks and personal mixes built from your listening.
  </>
);

export const NAVIDROME_TOML: ReactNode = (
  <>
    Navidrome only shows tags it has been told about. This snippet for <code>navidrome.toml</code> maps Nomarr's{" "}
    <code>nom:</code> tags to fields Navidrome can filter and sort on. Add it, restart Navidrome, and rescan.
  </>
);

export const PLUGIN_ENROL: ReactNode = (
  <>
    The plugin signs itself in with a one-time code, so no password or API key goes into Navidrome. Make a code, paste
    it into the plugin's Enrolment Code setting and save; the plugin trades it for its own credential on its next start.
    A code works once and expires after 15 minutes. Revoking a plugin here signs it out; it needs a new code to come
    back.
  </>
);

export const PERSONAL: ReactNode = (
  <>
    Personal mixes are built from what you actually play, so they come from the Navidrome plugin, which knows your
    listening history; Nomarr finds songs near your favourites and groups them into mixes.
  </>
);

export const MOOD_MIX_INTRO: ReactNode = (
  <>
    A mood mix finds songs with the same <i>kind</i> of a mood as your seed: &ldquo;happy, but the same happy&rdquo;.
    Pick a song and a mood, and Nomarr lists the songs tagged with that mood whose reasons for it are closest to the
    seed's, best first.
  </>
);

export const MOOD_MIX_HOW: ReactNode = (
  <>
    Each mood has its own detector that scores a song by weighing about a hundred small signals. A mood mix compares
    which signals drove the score, not the score itself, using the most typical moment of each song. Only songs that
    carry the mood in their <code>mood regular</code> tags (or stronger) are offered, and the seed needn't carry it.
    Nomarr builds the index by itself when it is missing or songs have changed; you can also rebuild it here.
  </>
);

export const SONG_PATH_INTRO: ReactNode = (
  <>
    Pick a song to start from and a song to end on. Nomarr makes a playlist that moves from one to the other in small,
    even steps of sound, without repeating a song and without bunching one artist together.
  </>
);

export const SONG_PATH_HOW: ReactNode = (
  <>
    Every analysed song has a fingerprint of its sound. Nomarr draws a straight line between the fingerprints of your
    two songs and marks evenly spaced points along it, one per song in the playlist. For each point it looks at the
    songs that sound closest, then tidies the choice so no step is a much bigger jump than the others. A song is used
    once, and each artist's next song is pushed further down, the same rule every Nomarr mix follows.
  </>
);

export const SONG_MIX_BACKBONE: ReactNode = (
  <>
    The sound model is the analysis whose fingerprints the search compares. The default is the one Nomarr is set up to
    use and suits most libraries. Another model can group songs differently; the number beside each is how many songs it
    has analysed.
  </>
);

export const SONG_MIX_SEASONAL_LABEL = "Seasonal songs";

export const SONG_MIX_SEASONAL: ReactNode = (
  <>
    Songs you confirmed as seasonal (Christmas, Halloween) stay out of the result by default. The exception: when the
    start or end song of a path, or a song you add to a mix, is itself seasonal, seasonal songs are allowed in the
    result. A song you subtract does not count. Choose to include them to allow them every time.
  </>
);

export const SONG_PATH_ADVANCED: ReactNode = <>A longer path takes smaller steps between songs.</>;

export const ALCHEMY_INTRO: ReactNode = (
  <>
    Pick songs you want more of and, if you like, songs you want less of. Nomarr makes a mix that sounds like the first
    group and steers away from the second.
  </>
);

export const ALCHEMY_HOW: ReactNode = (
  <>
    Each song becomes a point in the sound space. Nomarr adds up the songs you want more of, subtracts the songs you
    want less of, and looks for the songs closest to the result. A song with a higher weight pulls harder. The songs you
    picked never appear in the mix, and each artist's next song is pushed further down, as in every Nomarr mix.
  </>
);

export const ALCHEMY_ADVANCED: ReactNode = (
  <>
    A weight of 1 is an equal say; 0.1 is a nudge, 10 is a shove. If what you add and subtract cancel out exactly, there
    is no direction to search and Nomarr says so.
  </>
);

export const SONG_MIX_SAVE: ReactNode = (
  <>
    Download the playlist as an <code>.m3u</code> file for Navidrome&rsquo;s playlists folder.
  </>
);

/** Under a mood mix when the mood or seed song selected now is not the ones the list was made with. */
export const MOOD_MIX_FORM_CHANGED = "The mood or seed song changed. Press Make mix to update this list.";
