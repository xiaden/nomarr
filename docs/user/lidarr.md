# Lidarr connection

An optional connection to [Lidarr](https://lidarr.audio). It is off until you turn it on in Settings, and while it is off nothing else in Nomarr mentions Lidarr.

## Turning it on

Settings, Connections, Lidarr (optional): tick **Connect to Lidarr**, enter Lidarr's address (for example `http://lidarr:8686`) and its API key (Lidarr, Settings, General), save, then press **Test connection**. The key is stored encrypted and never shown again.

Nomarr finds each song in Lidarr by file path. When Lidarr and Nomarr mount the music at different paths, Lidarr's root folders are tried first (the library-relative path is placed under each one); if that does not match, set **Lidarr path mapping** to pairs of `lidarr-prefix:nomarr-prefix`, for example `/data/media/music/Music:/music`.

## What it does

**Conversions tell Lidarr.** When a conversion replaces `01 - Song.mp3` with `01 - Song.opus`, Lidarr would find the MP3 missing. Nomarr remembers each changed folder and asks Lidarr to rescan it: Lidarr drops the old track file and imports the new one. Nothing waits for Lidarr: if it is down, the folders stay queued (they survive a restart) and are retried after 1 minute, then 2, doubling up to an hour. Settings shows how many are waiting and the last problem, and can report them at once.

**Removing duplicates tells Lidarr too.** The folders of files deleted with **Remove the others** (Curate, Duplicates) go through the same queue, so Lidarr notices the files are gone. If Lidarr still monitors that track, it may download it again.

**Send to Lidarr.** With the connection on, each album of Curate, Re-acquire has a **Send to Lidarr** button, and each reason has **Send all to Lidarr** for all its albums (or all that match your search). Lidarr downloads whole albums, so the list is by album: an album is the folder its files lie in, and sending it covers every flagged song in that folder, whatever each was flagged for. Sending a whole reason does the same, so no album is ever half in line. Nomarr runs Lidarr's interactive search, picks the lossless release that is the edition you have, and tells Lidarr to download it. If the lossless copy that came still falls short, the song leaves the list marked "no better copy", since another download would bring nothing better (a switch under Curate, Formats turns this off).

The edition matters because Lidarr refuses a download with fewer tracks than the files it would replace, for example the standard album where you have the deluxe one. Nomarr compares playing times: the edition selected in Lidarr against each release, whose length follows from the size of its MP3 version. A release more than 20 seconds off is not downloaded, and when only other editions are on offer the row says so. If the length of a release or of your edition is not known, the title decides.

![Re-acquire: the Sent to Lidarr card, and albums with what Lidarr did for each](../screenshots/reacquire.png)

The albums you send wait in line, and Nomarr works through it one album at a time, 15 seconds between searches. An album sent by its own button goes first. The line is stored, so it goes on after a restart. The **Sent to Lidarr** card shows how many songs and albums wait, the album being worked on, and how many albums were sent to download, have arrived, had no lossless release or only another edition, and so on. A long list can take days.

The line goes on hold, and says why, when:

- Lidarr already has 40 albums to download (albums sent by their own button are still sent)
- Lidarr is down, or the connection is switched off
- Lidarr has paused all its indexers after errors, so its searches would find nothing
- Lidarr's searches find nothing at all, for example because the login of an indexer has expired. When a search comes back empty, Nomarr searches a few of your biggest albums too; if none of them is found either, your songs stay in line instead of being marked as not found

Nomarr tries again every minute (every 15 minutes when searches find nothing at all) and goes on by itself. **Stop** takes every waiting album out of line; downloads Lidarr has already started go on.

Each album row shows what happened to it: downloading, already in Lidarr's queue, no lossless release to download (and whether Lidarr found nothing, only other albums, or only lossy copies), only other editions found, not in your Lidarr library (Lidarr only searches for artists it already has, so add the artist there and try again), or the reason it failed (with a **Try again**). If files have changed since the last scan, for example because Lidarr has already replaced them, nothing is sent and the row asks you to scan the library first. Lidarr can lose a download, for example when it restarts. If an album has been gone from its queue for an hour and your files are still the old ones, the row says so and you can send it again. When an album's songs came to different outcomes, the row shows the one that matters: something still going on first, then a failure, then a download. A song leaves the list when a scan finds its new file, and it is analysed again then; it also leaves when you dismiss it or its album.

**Add missing artists to Lidarr** (Settings, Connections, off by default). Lidarr only searches for artists it already has. With this on, sending an album whose artist Lidarr lacks adds that artist first, using the default profiles of Lidarr's root folder and with nothing monitored, so nothing else is downloaded. The artist is the one the song's top folder is named after, and it is added only when exactly one artist has that name; otherwise the row says why not, and you can add the right one in Lidarr yourself. Lidarr then has to scan the folder before Nomarr can search, which takes from a minute to several hours depending on what else Lidarr is doing. The row shows **Artist added to Lidarr** until then. After the scan the song goes back in line by itself, also after a restart.

**Files Lidarr has not matched.** Lidarr leaves a file unmatched when its tags differ too much from the album's in MusicBrainz, for example when only the guest artist is named, and it cannot replace a file it has not matched. When you send an album with such a song, Nomarr asks Lidarr which song it takes the file for, and confirms that when the title is the same (additions such as "feat." or "(edit)" don't count) and the length is within 5 seconds. The album may be another one, such as the album a single is from; that album is then downloaded. Other files in the same folder that belong to the same album are confirmed along with it, so that the download replaces them too. Only Lidarr's record changes: the file stays where it is, and Lidarr writes tags to it only if you have set Lidarr to tag all files. The row shows **Matched in Lidarr** until Lidarr has taken that in, and then the search starts by itself. Otherwise the row says what Lidarr takes the file for, or that it found no album.

Nomarr never edits Lidarr's quality profiles, cutoffs or indexers.
