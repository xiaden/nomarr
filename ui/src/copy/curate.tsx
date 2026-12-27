/**
 * Explanation copy for Curate. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

import { plural } from "@/lib/format";

export const CURATE_INTRO: ReactNode = (
  <>
    Tidy the tags your files came with: fix a misspelt artist, fold &ldquo;Hip-Hop&rdquo; and &ldquo;Hip Hop&rdquo;
    together, or pull a few songs out under a better value. Changes land in Nomarr first; your files are updated the
    next time tags are written.
  </>
);

export const CURATE_HOW: ReactNode = (
  <>
    <b>Rename</b> changes one value everywhere it's used; if the new value already exists, the two become one.{" "}
    <b>Merge</b> folds several values into the one you pick, moving every song onto it. <b>Split</b> moves just the
    songs you tick onto a new value and leaves the rest. <b>Remove</b> takes a value off every song that has it; their
    other values stay. Nomarr's own <code>nom:</code> tags aren't editable here — they come from the models, and your
    edits would be overwritten by the next analysis.
  </>
);

export const PENDING: ReactNode = (
  <>
    Edits change Nomarr's record of your tags straight away, so search, playlists and Explore see them immediately.
    Writing them puts the same values into the files, so other players see them too.
  </>
);

export const EDIT_SONG: ReactNode = (
  <>
    Change a song's title, artist, album or genre. Separate several artists or genres with a semicolon (
    <code>Rock; Pop</code>); clear a box to remove that tag. Like every edit here, the file itself is updated on the
    next tag write.
  </>
);

export const SOUND_INTRO: ReactNode = (
  <>
    A genre name only means something if you know the scene. These checks hold your genre tags up against how the songs
    actually sound: genres a song carries that its sound-alikes don&rsquo;t, genres its sound-alikes agree on that it
    lacks, and tiny genres that could fold into one you already use.
  </>
);

export const SOUND_HOW: ReactNode = (
  <>
    Every song has a list of its nearest songs by sound, from the same embeddings the playlists use. The first 30 of
    those that carry a genre <b>vote</b> with their genres. Songs by the same artist don&rsquo;t vote: an album&rsquo;s
    tracks sound alike and share their tags, so they would vouch for each other&rsquo;s mistakes.
    <br />
    <br />
    Counting votes alone would always say Rock or Pop, because half the library carries them. So a genre only{" "}
    <b>tells</b> something when it turns up among the 30 more often than its share of your library predicts, and the
    rarer it is, the more a few votes mean: three votes for a genre on 0.2% of your songs say far more than eighteen for
    one on half of them. &ldquo;3/30&rdquo; next to a genre is its votes; hover it for its share of the library.
    <br />
    <br />A genre is suggested for <b>removal</b> when a song&rsquo;s sound-alikes carry its family (Rock, Electronic,
    Hip Hop…) less often than random songs would, so Hard Rock against Indie Rock is never a disagreement; every genre
    of that family on the song is offered, so Rockabilly counts as Rock. A genre is suggested for <b>adding</b> when the
    sound-alikes carry it far more often than its share of your library predicts. Both are scored as how unlikely that
    is by chance, so one list holds both, clearest first, and nothing is cut off: stop reading where the suggestions
    stop being right. A suggestion two or more songs of an album share is offered once for all of them.
  </>
);

export const GENRES_INTRO: ReactNode = (
  <>
    Genres to remove (red) and to add (dashed), clearest first. Click a genre to apply it, <b>(i)</b> to see what the
    genre is, <b>&times;</b> if the suggestion is wrong for that song or album. Nothing moves until you refresh, and
    every change can be undone for a few seconds before it is sent.
  </>
);

export const FORMATS_INTRO: ReactNode = (
  <>
    Convert a library, or one folder of it, to a single format and bitrate. Each converted file replaces its original:
    same folder, same name, new extension, with its tags and cover art carried over. Nomarr moves the song&rsquo;s
    analysis, tags and edits to the new file, so nothing has to be analysed again.
  </>
);

export const FORMATS_HOW: ReactNode = (
  <>
    <b>The plan</b> is worked out from what Nomarr already knows about each file (format and size), so it is quick but
    approximate; the conversion itself reads each file properly before deciding.
    <br />
    <br />
    <b>Lossless files</b> (FLAC, ALAC) are converted when &ldquo;Convert lossless files&rdquo; is on. <b>Lossy files</b>{" "}
    (MP3, AAC, Vorbis…) are converted only into a lossy format, since a lossy file turned into FLAC just gets bigger.
    Files already in the target format are left alone, as are lossy files under the &ldquo;keep under&rdquo; bitrate if
    you set one.
    <br />
    <br />
    <b>Re-acquire</b>: Nomarr notes what each file was (e.g. &ldquo;mp3 128k&rdquo;) the first time it converts or
    analyses it. A converted file also carries that note, so the list is rebuilt from the files if the library is
    cleared. A file is flagged for re-acquiring when it was under the bitrate set for its format, was sampled under
    38&nbsp;kHz, or its sound stops short of the cutoff (a &ldquo;FLAC&rdquo; made from an MP3 does). It is still
    converted; the flag just puts it on the Re-acquire list. A lossy file over its bar, such as a 320k MP3, is not
    flagged for being turned into something smaller. Changing a bar changes the list at once.
    <br />
    <br />
    Converted songs get their new tags written on the next tag write, which starts by itself when the run ends.
  </>
);

export const FORMATS_WARNING: ReactNode = (
  <>
    Originals are deleted once their conversion checks out. Players that know songs by file path, such as Navidrome,
    will see new songs: their stars, ratings and play counts don&rsquo;t carry over. Nomarr&rsquo;s own Navidrome
    playlists are unaffected.
  </>
);

export const REACQUIRE_INTRO: ReactNode = (
  <>
    Songs whose file, or the file they were converted from, falls short of the quality you set, grouped by why and then
    by album. Find better copies and replace them; dismiss an album, or a song of it, once you have, or if you&rsquo;re
    happy with it as it is. A dismissed song stays off the list, even after the library is cleared and scanned again.
  </>
);

export const leftOutLine = (songs: number): string =>
  `${plural(songs, "song")} ${songs === 1 ? "is" : "are"} left out: Lidarr\u2019s lossless copy was no better.`;

export const LEFT_OUT_POINTER = "Change this under Formats, Re-acquire bars and more.";

export const CLEAN_TAGS_HOW: ReactNode = (
  <>
    When a file is converted, its old container&rsquo;s own fields can come along as if they were tags: an M4A&rsquo;s{" "}
    <code>major_brand</code>, <code>minor_version</code>, <code>compatible_brands</code>, <code>handler_name</code> and
    the like, and iTunes&rsquo; <code>iTunSMPB</code> (gapless timing) and <code>iTunNORM</code> (Sound Check), which
    describe the old encoding, not this one. This removes them from Opus, Ogg, FLAC and MP3 files, plus a{" "}
    <code>language</code> of &ldquo;und&rdquo;, which says nothing. M4A files keep their own fields, MP3s keep the
    gapless data iTunes writes itself, and every other tag stays. It also gives the MusicBrainz tags of Opus, Ogg and
    FLAC files the names those formats use (<code>MUSICBRAINZ_ALBUMID</code>, not <code>MusicBrainz Album Id</code>), so
    that other programs, such as Lidarr, can read them. Only files with something to put right are rewritten; files
    changed since the last scan are left until it has seen them.
  </>
);

export const DUPLICATES_INTRO: ReactNode = (
  <>
    Songs that are the same recording held more than once, found from evidence and shown with how their files differ.
    Nothing is removed unless you choose which file to keep and confirm.
  </>
);

export const DUPLICATES_HOW: ReactNode = (
  <>
    Each group says how it was found, most trustworthy first. <b>Same MusicBrainz recording</b>: the files carry the
    same recording ID in their tags. <b>Identical fingerprint</b>: the first minute of audio is bit for bit the same.{" "}
    <b>Sounds the same</b>: the stored sound vectors are nearly identical and the lengths differ by under two seconds;
    this finds copies in different formats. A remaster, a live take or a different edit is a different recording, so it
    sits in a group only when the evidence says otherwise: check the length and the &ldquo;sounds different&rdquo; flag
    before removing anything. The copy marked <b>Suggested</b> is lossless if there is one, then the higher bitrate; it
    is a suggestion, and you can keep any file. <b>Keep both</b> remembers your answer and hides the group until a new
    copy appears. <b>Remove the others</b> deletes the other files from your disk and cannot be undone.
  </>
);

export const DUPLICATES_REMOVE_WARNING: ReactNode = (
  <>
    The files are deleted from your music folder. Players that track files by path, such as Navidrome or Lidarr, lose
    them too. There is no undo.
  </>
);

export const SEASONAL_INTRO: ReactNode = (
  <>
    Nomarr knows the holidays radio plays music for and looks for their songs in your library. Nothing changes a mix
    until you accept a suggestion. Each holiday gets its own mix while it is on; its checkbox says whether its songs
    stay out of everyday mixes the rest of the year.
  </>
);

export const SEASONAL_HOW: ReactNode = (
  <>
    Nomarr looks for evidence in this order, most trusted first. <b>Your own mark</b> on a song always wins.{" "}
    <b>Genre and title or album</b>: a genre such as &ldquo;Christmas Music&rdquo;, and a seasonal word in the title or
    album too. <b>Well-known song</b>: the song or its album is on a list of each holiday&rsquo;s known songs, made from
    Wikipedia and radio staples. A cover counts too, unless other songs share the title. <b>Title or album</b>: only the
    word, such as &ldquo;Christmas&rdquo;; the words are few on purpose, so a song called &ldquo;Santa Monica&rdquo; is
    left alone. <b>Genre only</b>: just the genre. It comes last because many files carry one genre list for everything
    an artist made. Each suggestion shows its reason. Accepting it marks the song; rejecting it is remembered, so a
    later look never suggests it again. A marked song can be unmarked at any time. The dates of each season are in
    Settings.
  </>
);
