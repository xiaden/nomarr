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
    strongest moods, <code>mood loose</code> the widest set — pick the tier that suits how picky the playlist should
    be. &ldquo;All&rdquo; keeps songs that pass every rule; &ldquo;any&rdquo; keeps songs that pass at least one.
  </>
);

export const NSP: ReactNode = (
  <>
    Navidrome reads smart playlists from <code>.nsp</code> files (JSON rules) in its playlists folder. Download the
    file and drop it there; Navidrome picks it up on its next scan. Nomarr's tags need to be readable by Navidrome —
    the Navidrome tab has the configuration for that.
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

export const PERSONAL: ReactNode = (
  <>
    Personal mixes are built from what you actually play, so they come from the Navidrome plugin, which knows your
    listening history; Nomarr finds songs near your favourites and groups them into mixes.
  </>
);
