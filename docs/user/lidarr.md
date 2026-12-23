# Lidarr connection

An optional connection to [Lidarr](https://lidarr.audio). It is off until you turn it on in Settings, and while it is off nothing else in Nomarr mentions Lidarr.

## Turning it on

Settings, Lidarr (optional): tick **Connect to Lidarr**, enter Lidarr's address (for example `http://lidarr:8686`) and its API key (Lidarr, Settings, General), save, then press **Test connection**. The key is stored encrypted and never shown again.

Nomarr finds each song in Lidarr by file path. When Lidarr and Nomarr mount the music at different paths, Lidarr's root folders are tried first (the library-relative path is placed under each one); if that does not match, set **Lidarr path mapping** to pairs of `lidarr-prefix:nomarr-prefix`, for example `/data/media/music/Music:/music`.

## What it does

**Conversions tell Lidarr.** When a conversion replaces `01 - Song.mp3` with `01 - Song.opus`, Lidarr would find the MP3 missing. Nomarr remembers each changed folder and asks Lidarr to rescan it: Lidarr drops the old track file and imports the new one. Nothing waits for Lidarr: if it is down, the folders stay queued (they survive a restart) and are retried after 1 minute, then 2, doubling up to an hour. Settings shows how many are waiting and the last problem, and can report them at once.

**Removing duplicates tells Lidarr too.** The folders of files deleted with **Remove the others** (Curate, Duplicates) go through the same queue, so Lidarr notices the files are gone. If Lidarr still monitors that track, it may download it again.

**Send to Lidarr.** With the connection on, each row of Curate, Formats, Re-acquire has a **Send to Lidarr** button, and each reason has one for every song shown. Lidarr searches albums, so a song stands for its album: Nomarr runs Lidarr's interactive search, picks the lossless release closest to "artist - album", and tells Lidarr to download it. Searches are 15 seconds apart. Each row then shows what happened: downloading, already in Lidarr's queue, no lossless release found, not found in Lidarr, or the reason it failed (with a **Try again**). The song leaves the list when its replaced file is scanned, or when you dismiss it.

Nomarr never edits Lidarr's quality profiles, cutoffs or indexers.
