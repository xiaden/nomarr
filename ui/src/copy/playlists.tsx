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
    and drop it there; Navidrome picks it up on its next scan. Nomarr's tags need to be readable by Navidrome; the
    Navidrome section of Settings has the configuration for that.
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

export const MIX_START_LABELS: Record<"song" | "mood" | "path" | "blend", { name: string; help: string }> = {
  song: { name: "A song", help: "More that sound like it" },
  mood: { name: "A mood", help: "The songs with most of it" },
  path: { name: "Song to song", help: "A smooth trip between two" },
  blend: { name: "A blend", help: "More like these, less like those" },
};

export const MAKE_MIX_HOW: ReactNode = (
  <>
    Every analysed song has a fingerprint of its sound, and a mix lists the songs whose fingerprints are closest to what
    you pick. <b>A song</b> lists songs that sound like it; keep it to one mood and Nomarr lists only songs that carry
    that mood, closest first, comparing the signals behind the mood rather than the score. <b>A mood</b> draws at random
    from the songs where that mood is strongest, so it needs no song and changes each time. <b>Song to song</b> marks
    evenly spaced points on a straight line between the fingerprints of two songs, one per song in the playlist, and
    takes the closest song to each, so no step is much bigger than the others. <b>A blend</b> adds up the songs you want
    more of, subtracts the songs you want less of, and lists the songs closest to the result; a song with a higher
    weight pulls harder. A song is used once, the songs you picked never appear in the mix, and each artist&rsquo;s next
    song is pushed further down, the same rule every Nomarr mix follows.
  </>
);

export const MIX_MOOD_NOTE = "With a mood the mix uses the mood index, not the sound model. It holds up to 100 songs.";

/** Under the moods of a mix that starts from one. */
export const MIX_MOOD_START_NOTE =
  "Picks at random from the songs where this mood is strongest, up to 100. Press Make mix again for another set.";

/** Under a made mix when the form says something else than the mix was made with. */
export const MIX_FORM_CHANGED = "The songs or options changed. Press Make mix to update the result below.";

export const DOWNLOAD_PLAYLIST_NOTE: ReactNode = (
  <>
    Saves a playlist file (<code>.m3u</code>) to this device, for a player that can reach your music folder. Nomarr
    sends nothing to Navidrome. To have a copy land there too, set a playlist folder that Navidrome reads in
  </>
);

/** After the browser has taken the file. */
export const downloadedPlaylist = (name: string): string => `Downloaded ${name}.m3u to this device.`;

/** The note beside a song in a made list: how close it sounds, from 0 to 1. */
export const matchNote = (score: number): string => `match ${score.toFixed(2)}`;

/** Under a list longer than one playlist file holds. */
export const downloadPlaylistCut = (listed: number, max: number): string =>
  `A playlist file holds at most ${max} songs. The first ${max} of ${listed} go in.`;

export const SONG_MIX_BACKBONE: ReactNode = (
  <>
    The sound model is the analysis whose fingerprints the search compares. The default is the one Nomarr is set up to
    use and suits most libraries. Another model can group songs differently; the number beside each is how many songs it
    has analysed.
  </>
);

export const SONG_MIX_SEASONAL_LABEL = "Seasonal songs";

/** Under the choice; the exceptions are in "How does it work?". */
export const SONG_MIX_SEASONAL_HELP = "Christmas and Halloween songs you marked in Curate.";

export const SONG_MIX_SEASONAL: ReactNode = (
  <>
    Songs you confirmed as seasonal (Christmas, Halloween) stay out of the result by default. The exception: when the
    start or end song of a path, or a song you add to a mix, is itself seasonal, seasonal songs are allowed in the
    result. A song you subtract does not count. Choose to include them to allow them every time.
  </>
);

export const ALCHEMY_ADVANCED: ReactNode = (
  <>
    A weight of 1 is an equal say; 0.1 is a nudge, 10 is a shove. If what you add and subtract cancel out exactly, there
    is no direction to search and Nomarr says so.
  </>
);
