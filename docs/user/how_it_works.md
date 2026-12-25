# How Nomarr works

What runs when Nomarr listens to a song, what each part of it does, and what ends up in your files.

## The pieces

- **Three models per song** — two sound models (`effnet` and `musicnn`) listen to every song; moods, similar songs and the map come from them. A third, the text search model, makes the vector that lets you find a song by describing it, and does nothing else. You can add your own ONNX heads for the two sound models under `models/<sound model>/heads/<type>/`, then name their outputs in Research, Models (expert view); a sound model Nomarr doesn't know won't load, because each one needs its own audio settings in the code.
- **Custom Essentia build** — audio loading and preprocessing via a hardened Essentia fork. Corrupt files won't crash the application. This is why Docker-only is the supported path.
- **PostgreSQL + pgvector** — a separate database container (included in the compose file) stores all library, file, tag, scan, and ML metadata and the embedding vectors.

## Everything it does

- **Scan & tag** — analyze audio with ONNX-accelerated ML, write results to file metadata
- **Safe rescanning & move detection** — a file is treated as changed when either its modified time or its size differs, so edits that preserve the timestamp are still caught; and move detection refuses automatic relocation whenever the candidate match set was truncated, so a live duplicate is never repointed
- **File watching** — per-library modes (`off` / `event` / `poll`); the setup dialog turns on `poll`, and libraries created through the API start `off`
- **Calibration** — Nomarr ships fixed values that put every head's scores on one scale, so each song has its moods as soon as it is analysed and a score means the same in every library
- **Vector search** — find similar tracks, find songs from a description (text search, from a separate model that Nomarr's image downloads; songs analysed before it existed get their vectors by themselves in the background, whenever analysis has no work), explore your library by audio similarity, or on the library map (a UMAP layout of every song's embedding, kept current by Nomarr)
- **Navidrome integration** — not just playlist export, but real integration:
  - **Instant mix** — songs that sound like the one you are playing (through the Navidrome plugin)
  - **Smart playlist builder** — tag-based rules, downloaded as `.nsp` files that Navidrome keeps up to date
  - **Personal and mood-mix playlists** — built by the plugin from your listening history and from each song's moods
- **Lidarr connection (optional, off by default)** — tells Lidarr about files a conversion renames so it does not see them missing, and sends albums from Curate's Re-acquire list (listed by album) to Lidarr for a lossless copy; see [Lidarr](lidarr.md)
- **Playlist import** — pull Spotify or Deezer playlists into local M3U files with fuzzy matching
- **Tag curation** — fix genre and other tag values in bulk, and convert your library to a single format and bitrate
- **MusicBrainz IDs & duplicates** — reads the MusicBrainz IDs your files already carry (shown on each song, used first when matching imported playlists), and lists songs held more than once by recording ID, audio fingerprint and sound; you choose which copy to keep, and nothing is removed automatically
- **Full web UI** — Home, Explore, Playlists, Curate, Research, Settings
- **API access** — session auth for the UI, API keys for automation; failed logins are throttled (see `NOMARR_TRUSTED_PROXIES` in the [Deployment Guide](deployment.md))

## How fast it is

 | Library size | Setup | Time |
 | -------------- | ------- | ------ |
 | 30k songs | Nomarr, one RTX 2080 Ti | ~3.5 hours (measured: 40,292 songs in 4.5 hours) |
 | 30k songs | Nomarr, CPU only, 8 cores | ~38 hours (4.6 seconds per song, measured on 130 songs) |

## What ends up in your files

Nomarr writes tags using the `nom:` namespace prefix:

```
nom:mood-strict = ["Happy", "Party-like", "Has vocals"]
nom:mood-regular = ["Happy", "Party-like", "Has vocals", "Relaxed"]
nom:mood-loose = ["Happy", "Party-like", "Has vocals", "Relaxed", "Mainstream"]
```

Aggregated mood tags combine predictions across multiple model heads into three tiers (strict ⊂ regular ⊂ loose). A head Nomarr ships no calibration for gets no mood tiers and no scores. Whether you get any of them depends on each library's write mode (Home → Write tags): `none` removes Nomarr's tags from the files, `minimal` (the setup default) writes the three mood tiers; `full` also writes each head's calibrated score as `nom:<label>` and is currently not selectable in the UI.
