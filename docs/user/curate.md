# Curate

**Tidy the tags your music came with, check genres against how songs sound, and convert a library to one format**

The **Curate** area of the web UI has eight tabs: **Genres**, **Small genres**, **Seasonal**, **All values**, **Edit one song**, **Formats**, **Duplicates** and **Re-acquire**. A banner above the tabs appears when edits are waiting to be written into your files.

## How edits reach your files

Every edit in Curate changes Nomarr's record of your tags straight away, so search, playlists and Explore see it immediately. Your files change only when the tags are written. When edits are waiting, a card at the top of the area reads "N files have edits not yet written into the file" with a **Write them now** button. Otherwise they are written the next time tags are written for the library (see [Home](home.md)).

Nomarr's own `nom:` tags are not editable here. They come from the models, and your edits would be overwritten by the next analysis.

### Files another app changed

If a tag editor, or something like Lidarr retagging, changed a file after Nomarr read it, Nomarr leaves that file alone when writing. The card then adds "N of them were changed by another app" and asks which tags should win:

- **Write Nomarr's tags over them** - Nomarr's tags replace what is in those files.
- **Keep the files' tags** (asks for confirmation) - Nomarr takes the tags the files have now. Edits you made to those songs here and have not written yet are lost.

> **A scan decides for the file.** You only get this choice until the next scan. A scan reads every changed file again, so its tags replace Nomarr's, and edits to that song you have not written yet are lost. If you edit your music in more than one app, set **Watch for changes** to **Off** and scan by hand, after you have written your Curate edits.

## Genres

Compares each song's genre tags with how the song sounds. Every song has a list of its nearest songs by sound, from the same embeddings the playlists use. The first 60 of those that carry a genre vote with their genres; tracks by the same artist do not vote, since an album's tracks share tags. A genre is suggested for removal when the song's sound-alikes carry its family (Rock, Electronic, Hip Hop...) less often than random songs would, and suggested for adding when they carry it far more often than its share of your library predicts.

Suggestions are grouped by album, clearest first. Genres to remove are red, genres to add are dashed.

1. If the tab shows **Build the sound index**, click it once. Building compares every song with every other and takes about a minute on a library of tens of thousands.
2. Use the **All / Remove / Add** switch and the **Family** menu to narrow the list.
3. Click a genre to apply it. **Undo** is offered right there.
4. Click **(i)** next to a genre to see what it is (this looks the genre up on Wikipedia, so it needs internet access).
5. Click **x** if the suggestion is wrong for that song or album. **Dismissed** shows what you said no to; **Suggest again** brings one back.
6. **Refresh** recomputes the list with your changes. Nothing reshuffles until you click it.

## Small genres

Genres with the fewest songs first, to catch near-duplicates and typos. For each genre you can play its songs and:

- **Move this song** to another genre the song's sound-alikes agree on, or **Remove from this song**;
- **Merge every song into it** (the genre it is merged into is chosen from the menu), or **Remove from every song**;
- **Keep it** if the small genre is intentional. **Kept** lists those, and **List it again** undoes it.

## Seasonal

Nomarr knows the holidays radio plays music for: New Year's, Valentine's Day, Mardi Gras, St. Patrick's Day, the Fourth of July, Oktoberfest, Halloween and Christmas. It looks for their songs in your library and suggests them; nothing changes a mix until you accept a song. Each holiday gets its own mix while it is on.

Each holiday has a checkbox, such as **Keep Halloween out of everyday mixes**. On, its songs play only in its own mix, and plays of them do not shape anyone's taste. Off, they also play the rest of the year. Christmas and Halloween start on; the others start off, since love songs and Irish songs are good songs in any month.

Press **Look for seasonal songs** to scan, then use **Songs to show** to switch between **To review**, **Marked** and **Rejected**. The **Season** and **Evidence** menus narrow the list.

Each suggestion shows why it was suggested, most trusted first: **Your mark** (always wins), **Genre and title or album** (a genre such as Christmas Music or Holiday, and a seasonal word in the title or album too), **Well-known song** (the song or its album is on a list of the holiday's known songs, made from Wikipedia and radio staples; a cover counts too, unless other songs share the title), **Title or album** (only the word; the words are few, so "Santa Monica" is left alone) and **Genre only** (just the genre; it comes last because many files carry one genre list for everything an artist made). Mark or reject a song with its buttons, or, with one season chosen, **Mark all** to accept every suggestion for it (narrowed by the evidence you chose). A rejected song is never suggested again until you put it back to review, and a marked song can be unmarked. **Mark a song yourself** adds one the scan missed. The dates of each season are set in **Settings**, under Playlists and Navidrome (**Season dates**).

Mixes leave songs of the kept-out holidays out by default and have a **Seasonal songs** choice; see [Playlists](playlists.md#make-a-mix).

## All values

Every value of one tag, most used first: choose the tag (artist, album or genre) and search by prefix.

- **Rename** changes a value everywhere it is used; if the new value already exists, the two become one.
- **Merge**: tick two or more values, pick the one to keep, and click **Merge**. Every song moves onto it.
- **Split**: click a value to list its songs, tick some, type a new value and click **Split**. Only the ticked songs move.
- **Remove** (trash icon, asks for confirmation) takes the value off every song that has it; their other values stay.

## Edit one song

Search for a song, then edit its title, artist, album or genre. Other tags are not offered, because Nomarr doesn't write them into files. Separate several artists or genres with a semicolon (`Rock; Pop`); clear a box to remove that tag. Click **Save** (or **Discard**). Renaming or clearing the artist does the same to that name in `artists`, and the other way round; when you edit both, each is saved as you typed it.

## Formats

Converts a library, or one folder of it, to a single format and bitrate. The defaults are Opus at 160 kbps (variable bitrate). The other targets are AAC (.m4a), MP3 and FLAC.

> **Warning: originals are deleted.** Each converted file replaces its original (same folder, same name, new extension) once the conversion checks out. There is no undo; back up first if you want the originals. Players that know songs by file path, such as Navidrome, will see new songs: their stars, ratings and play counts do not carry over for converted files. Nomarr's own Navidrome playlists are unaffected.

> **Library managers keep the old paths.** With the [Lidarr connection](lidarr.md) on, Nomarr asks Lidarr to rescan the folders it changed, so you don't have to. Without it, Lidarr, beets and similar apps that track your files by path still list the deleted originals. While a run goes on, each Lidarr rescan logs "file not found" for every converted song, and Lidarr may decide those songs are missing. Before converting files another app manages, pause its rescans and automatic searches, or run the conversion when it is idle; afterwards tell it to rescan (in Lidarr: **Rescan Folders**, or `POST /api/v1/command` with `{"name": "RescanFolders"}`). With or without the connection, check that its quality settings accept Opus, so it doesn't try to "upgrade" the converted songs.

Converting and cleaning format-specific tags are refused in a library whose write mode is "none", because both replace or rewrite its files.

Tags and cover art are carried over, and Nomarr moves the song's analysis, tags and edits to the new file, so nothing is analysed again.

1. Under **What to convert to**, choose **Convert to**, **Bitrate (kbps)** and whether to convert lossless files (FLAC, ALAC) and lossy files (MP3, AAC, Vorbis...). Lossy files are only ever converted into a lossy format, never FLAC. **Save** the settings. Under **Re-acquire bars and more** you can also set a "keep lossy files under" bitrate (default 0: every lossy file is converted), downmix to stereo (on by default) and how many files convert at once (default 2; each uses about one CPU core).
2. Under **Convert**, choose the library and optionally a folder inside it (blank means the whole library). Nomarr shows a plan: songs by current format, what happens to them, size now and after, and how many would be flagged. The plan comes from what Nomarr already knows, so it is approximate.
3. Click **Convert** and confirm. A progress line shows the current file; **Stop after the current files** ends the run early. Failures are listed when it ends (in Expert mode, under **Failures**); each one is also logged as it happens, as a `[convert] Failed <file>: <reason>` warning in Nomarr's log.

New tags for converted songs are written on the next tag write, which starts by itself when the run ends.

### Clean format-specific tags

Converted files can carry fields from the old container as if they were tags: an M4A's `major_brand`, `minor_version`, `compatible_brands`, `vendor_id`, `media_type`, `handler_name`, `creation_time`, and iTunes' `iTunSMPB` and `iTunNORM`, plus a `language` of "und". The **Clean format-specific tags** button on the Formats tab removes them from Opus, Ogg, FLAC and MP3 files in the chosen library and folder. M4A files keep their own fields, MP3s keep the gapless data iTunes writes, and every other tag stays. It also gives the MusicBrainz tags of Opus, Ogg and FLAC files the names those formats use (`MUSICBRAINZ_ALBUMID`, not `MusicBrainz Album Id`), so that other programs, such as Lidarr, can read them. Only files with something to put right are rewritten.

## Duplicates

Lists songs that are the same recording held more than once. Each group says how it was found, most trustworthy first:

1. **Same MusicBrainz recording** - the files carry the same recording ID in their tags (Picard and similar taggers write it).
2. **Identical fingerprint** - the first minute of audio is the same, bit for bit, and the lengths differ by at most two seconds. A radio edit and an extended mix can share their first minute, so without the length they would look alike.
3. **Sounds the same** - the stored sound vectors are nearly identical (cosine similarity 0.995 or more) the lengths differ by at most two seconds, and the titles are the same apart from capitals and punctuation. This finds copies in different formats. The title matters because the vectors cannot tell a Japanese or English version, an instrumental or a censored version from the original. It needs the sound index (see Genres), and the tab says so while it is still being built.

A remaster, a live take or a different edit is a different recording; check each file's length, and the red "Sounds different from the suggested copy" note, before removing anything. The copy marked **Suggested** is the lossless one if there is one, then the higher bitrate; any file can be kept by choosing it.

- **Keep both** remembers your answer for every pair in the group and hides it (undo is offered). A new copy of the song brings the group back.
- **Remove the others** asks for confirmation, then deletes the other files from disk and removes them from Nomarr. It cannot be undone, and apps that track files by path (Navidrome, Lidarr) lose them too; with the [Lidarr connection](lidarr.md) on, Lidarr is told. It is refused while the library is scanning or writing tags, and in a library whose write mode is "none".

Nothing is ever removed automatically.

## Re-acquire

Nomarr records what each file was (for example "mp3 128k, lowpass 16.0kHz") the first time it converts the file or analyses it; analysis measures the sound of the minute in the middle of every file that has no record yet. The record and the re-acquire flag are kept in Nomarr's database, on the song. A song that was converted or dismissed also carries its record in its file, as a note (`nom:conversionnote`) that is not one of your tags and is kept in every tag write mode, so after you clear the library data and scan and analyse it again the same songs are on the list again. A file that was never converted or dismissed carries no note: its sound is measured again. A song is flagged for re-acquiring when its source fell short: its bitrate was under the bar for its format, it was sampled under 38 kHz (twice the cutoff), or its sound stops short of the cutoff (a "FLAC" made from an MP3 does; so does a lossy file whose top end drops away by 12 dB or more between 15.5 and 19 kHz). Defaults: `mp3:224, aac:192, vorbis:192, opus:160, other:256` kbps and a 19 kHz cutoff; both are editable under **Re-acquire bars and more** on the Formats tab (set the cutoff to 0 to turn off the cutoff and sample-rate checks). A lossy file above its bar, such as a 320k MP3, is not flagged just for being turned into something smaller. Changing a bar, the cutoff, the target format or its bitrate changes the list at once, without a scan, an analysis or a conversion. Opus varies its bitrate, so an Opus 160k file often averages less than 160; when Opus is what you convert to, an Opus file is flagged only when it averages under 70% of your bitrate (112 for 160k).

Flagged songs are still converted. The **Re-acquire** tab lists them grouped by reason and then by album (the folder the files lie in), each album with its flagged songs, which you open with the arrow beside its name. The search box narrows the list to songs with your words in the title, artist, album or folder. Find a better copy, replace the file and scan the library: Nomarr compares the sound of the changed file with the old one, takes the song off the list when it is a different recording or copy, and analyses it again. A file whose tags alone changed stays on the list. Click **Dismiss** on an album if you are happy with it as it is: every flagged song in its folder leaves the list. Opened, an album lets you dismiss a single song instead. Dismissing marks the song as dismissed in Nomarr's database and, with the next tag write, in the note in its file, so it stays off the list, even after the library data is cleared and the files are scanned again.

A file with nothing in it is listed under **empty file** as soon as a scan sees it. It has no **Dismiss**, because there is nothing to keep; it leaves the list when you replace or delete it.

A song whose lossless copy came from Lidarr and still falls short is left off the list by itself and marked "no better copy", because another download would bring nothing better. This also works when Lidarr converts its downloads itself, for example to Opus, before Nomarr sees them. The mark is stored whatever the setting says, and it is written into the file's note on the next tag write. The **Re-acquire** tab says how many songs are left out and points to the switch **Leave out songs with no better copy** under **Re-acquire bars and more** on the Formats tab; turn it off to list them again. A new recording that replaces the file is measured afresh.
