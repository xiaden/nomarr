<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/nomarr-mark-dark.svg" />
    <img src="docs/assets/nomarr-mark-light.svg" alt="Nomarr logo: a record with a bite taken out of it" width="112" />
  </picture>
</p>

# Nomarr

**The interesting part between raw audio files and actually usable discovery data.**

<p align="center">
  <img src="docs/screenshots/map.gif" alt="A library of 46,668 songs as a cloud of coloured dots, turning slowly in space" width="720" />
  <br />
  <sub>A library of 46,668 songs, as Home shows it. Every dot is a song, songs that sound alike sit together, and the colour is the strongest mood.</sub>
</p>

Nomarr listens to your music library and writes the moods it hears into your files as tags. Not into some proprietary database that disappears when you switch tools. Your files. Your metadata. Portable forever.

> **Beta software.** It works and it is in daily use, but it is new to everyone else. Upgrades only go forward, so back up the database first.

## What it does

- **Tags moods you can trust.** Each mood has its own cut-offs, and a song only gets the ones it clearly reaches. Fewer tags, better playlists.
- **Shows you your library.** A map where songs that sound alike sit together: draw a line across it and get a playlist.
- **Finds songs by sound.** Search by name, by "more like this", or by describing it: *rainy late-night jazz*.
- **Makes playlists.** From a song, a mood, a trip between two songs or a blend. With the [Navidrome plugin](https://github.com/xiaden/nomarr-navidrome-plugin): Instant Mix and personal playlists from what you listen to.
- **Cleans up.** Fixes genres, finds duplicates, converts formats and, if you use Lidarr, asks it for better copies. Empty files are listed as soon as a scan sees them.
- **Exports its analysis.** With the API key, `GET /api/v1/export/songs` pages through every analysed song's tags and vectors. Read only.

It reads MP3, M4A, FLAC, Ogg Vorbis and Opus files, and ignores everything else.

| | |
| --- | --- |
| ![Home: the steps of the pipeline, with the library map beside them](docs/screenshots/home.png) | ![Explore: the library map with a line drawn across it, and the playlist that follows the line](docs/screenshots/explore.png) |
| **Home** | **Explore** |
| ![Playlists: a mix of 25 songs that sound like one song](docs/screenshots/playlists.png) | ![A song's moods by tier, with the table that explains why it got them](docs/screenshots/song.png) |
| **Playlists** | **Why a song has its moods** |

## Before you deploy

- **Docker only.** Nomarr depends on a custom build of its audio library, so running it any other way is on you.
- **An NVIDIA GPU makes a big difference.** 30,000 songs take about 3.5 hours on an RTX 2080 Ti and about 38 hours on 8 CPU cores.
- **It changes your files.** Writing tags and converting formats both do. Every library has a setting to write nothing.

## Getting started

```bash
git clone https://github.com/xiaden/nomarr.git
cd nomarr/docker
cp nomarr.env.example nomarr.env
cp nomarr-postgres.env.example nomarr-postgres.env
# Set the same new database password in both files (replace change-me).
# Edit compose.yaml: change the /media:/media volume to your music folder.
# Nomarr runs as uid 1000: it needs to write its config folder, and your
# music folder too if it writes tags or converts formats.
mkdir -p config && sudo chown 1000:1000 config
docker compose up -d
# No NVIDIA GPU? Run instead: docker compose -f compose.yaml -f compose.cpu.yaml up -d
docker compose logs nomarr | grep -A2 "AUTO-GENERATED ADMIN PASSWORD"
```

Open `http://localhost:8356` and sign in with that password; Nomarr then asks you to choose your own. The [Getting Started guide](docs/user/getting_started.md) covers GPU setup, reverse proxy and the first scan.

## Documentation

- **Using it:** [the docs website](https://xiaden.github.io/nomarr/), [what Nomarr writes into your files](docs/user/how_it_works.md#what-ends-up-in-your-files), [troubleshooting](docs/user/troubleshooting.md)
- **How it works:** [the models and the pieces](docs/user/how_it_works.md), [what Nomarr promises, and the tests that prove it](docs/specifications/README.md)
- **Working on it:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Questions, ideas and bugs:** [Issues](https://github.com/xiaden/nomarr/issues)

## Where this is going

Nomarr started as an attempt to bring back what [AcousticBrainz](https://acousticbrainz.org/) set out to do: an open description of how music sounds, built by the people who own it. Later, you will be able to share what Nomarr heard, if you choose to. **Nothing of this exists in 1.0, and Nomarr sends us nothing.** [Read the plan](docs/user/shared_dataset.md), and tell us what you think.

## Credits and licence

Built with [Essentia](https://essentia.upf.edu/) by the Music Technology Group, Universitat Pompeu Fabra, [ONNX Runtime](https://onnxruntime.ai/), [FastAPI](https://fastapi.tiangolo.com/) and [PostgreSQL](https://www.postgresql.org/).

Nomarr is free software under the [GNU Affero General Public License v3.0 or later](LICENSE): anyone who runs it as a service for others must give those users the source of what they run. The Essentia models are [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) and may not be used commercially without a licence from the MTG. Every third-party licence is listed in [NOTICE](NOTICE).
