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

Nomarr analyzes your music library with ML models and writes the results back into your files as tags. Not into some proprietary database that disappears when you switch tools. Your files. Your metadata. Portable forever.

> **Beta software** — it works and it is in daily use, but it is new to everyone else. Upgrades only go forward, so back up the database first.

---

## Why Nomarr?

Most music analysis tools do one of two things: index your library into a database you can't take anywhere, or dump CSVs that require a data science degree to actually use.

Nomarr writes directly into your audio files. The moods it hears become tags inside the file itself, where other music software can read them. Scan once, use everywhere. Rescan when you want. The tags stay with your library.

Nomarr supports MP3, M4A, FLAC, Ogg Vorbis and Opus files. It ignores every other file, including WAV, raw AAC, AIFF, WavPack, APE and WMA.

---

## Tags that actually mean something

Most ML taggers spray predictions at your files — 47 genres, 23 moods, whatever the model spits out. You end up with every song tagged "electronic" and "chill" because technically the model was 51% confident.

Nomarr takes a different approach: comparative analysis between model outputs. We run multiple embedding models on every track and only surface tags where there's meaningful agreement. Fewer tags, but tags you can actually trust.

Quality over quantity. Your playlists will thank you.

---

## How fast?

Real numbers, real hardware:

 | Library size | Setup | Time |
 | -------------- | ------- | ------ |
 | 30k songs | Nomarr, one RTX 2080 Ti | ~3.5 hours (measured: 40,292 songs in 4.5 hours) |
 | 30k songs | Nomarr, CPU only, 8 cores | ~38 hours (4.6 seconds per song, measured on 130 songs) |

GPU inference isn't optional if you value your time.

---

## What it looks like

The web UI has five areas, plus Settings behind the gear at the right end of the top bar:

- **Home** — the pipeline: what is happening, what needs you, and the controls of each step (read files, analyse, prepare search, write tags), with your library turning in 3D beside it, filling in as songs arrive; the first-run setup lives here until you add a library
- **Explore** — get to know your library: a zoomable map where songs that sound alike sit together, coloured by mood or genre, with playlists from a box or a line you draw on it; search by name or by describing the sound in words; charts of moods, genres and years
- **Playlists** — make a mix from a song, a mood, song to song (a playlist that walks from one to the other) or a blend (toward songs to add and away from songs to subtract), smart playlists, playlist import (Spotify/Deezer)
- **Curate** — check genres against how songs sound (songs that don't sound like their genre, genres a song probably has, small genres that could fold into bigger ones), rename/merge/split/remove any tag value, edit one song, convert the library to one format and bitrate (e.g. Opus 160k; deletes the originals and flags low-quality songs on a Re-acquire list), clean format-specific tags, review the holiday songs Nomarr suggests (Christmas, Halloween and six more) and choose, per holiday, whether the ones you confirm stay out of everyday mixes
- **Research** — blind experiments that compare ways of matching songs, score charts, models: how the tagging works under the hood
- **Settings** — every setting and all maintenance in one place, with a search: libraries, analysis, Navidrome, connections, indexes, licences. A switch in the top bar toggles Simple and Expert mode; every area is reachable in both.

<p align="center"><img src="docs/screenshots/motion.gif" alt="Short recording: Home, a line drawn across the library map that becomes a playlist, a mix from one song, and why a song got its moods" width="720"></p>

| | |
| --- | --- |
| ![Home: the steps of the pipeline, with the library map beside them](docs/screenshots/home.png) | ![Explore: the library map with a line drawn across it, and the playlist that follows the line](docs/screenshots/explore.png) |
| **Home** | **Explore** |
| ![Playlists: a mix of 25 songs that sound like one song](docs/screenshots/playlists.png) | ![A song's moods by tier, with the table that explains why it got them](docs/screenshots/song.png) |
| **Playlists** | **Why a song has its moods** |
| ![Curate: genre suggestions per album, with the sound check behind each](docs/screenshots/curate.png) | ![Research: the spread of each model head's scores](docs/screenshots/research.png) |
| **Curate** | **Research** |
| ![The library map in the light theme](docs/screenshots/light.png) | ![Home on a phone](docs/screenshots/phone.png) |
| **Light theme** | **On a phone** |

---

## Features

- **Scan & tag** — analyze audio with ONNX-accelerated ML, write results to file metadata
- **Safe rescanning & move detection** — a file is treated as changed when either its modified time or its size differs, so edits that preserve the timestamp are still caught; and move detection refuses automatic relocation whenever the candidate match set was truncated, so a live duplicate is never repointed
- **File watching** — per-library modes (`off` / `event` / `poll`); the setup dialog turns on `poll`, and libraries created through the API start `off`
- **Calibration** — Nomarr ships fixed values that put every head's scores on one scale, so each song has its moods as soon as it is analysed and a score means the same in every library
- **Vector search** — find similar tracks, find songs from a description (text search, from a separate model that Nomarr's image downloads; songs analysed before it existed get their vectors by themselves in the background, whenever analysis has no work), explore your library by audio similarity, or on the library map (a UMAP layout of every song's embedding, kept current by Nomarr)
- **Navidrome integration** — not just playlist export, but real integration:
  - **Instant mix** — songs that sound like the one you are playing (through the Navidrome plugin)
  - **Smart playlist builder** — tag-based rules, downloaded as `.nsp` files that Navidrome keeps up to date
  - **Personal and mood-mix playlists** — built by the plugin from your listening history and from each song's moods
- **Lidarr connection (optional, off by default)** — tells Lidarr about files a conversion renames so it does not see them missing, and sends songs from Curate's Re-acquire list to Lidarr for a lossless copy; see [Lidarr](docs/user/lidarr.md)
- **Playlist import** — pull Spotify or Deezer playlists into local M3U files with fuzzy matching
- **Tag curation** — fix genre and other tag values in bulk, and convert your library to a single format and bitrate
- **MusicBrainz IDs & duplicates** — reads the MusicBrainz IDs your files already carry (shown on each song, used first when matching imported playlists), and lists songs held more than once by recording ID, audio fingerprint and sound; you choose which copy to keep, and nothing is removed automatically
- **Full web UI** — Home, Explore, Playlists, Curate, Research, Settings
- **API access** — session auth for the UI, API keys for automation; failed logins are throttled (see `NOMARR_TRUSTED_PROXIES` in `docs/user/deployment.md`)

---

## Under the hood

For the technically curious:

- **Three models per song** — two sound models (`effnet` and `musicnn`) listen to every song; moods, similar songs and the map come from them. A third, the text search model, makes the vector that lets you find a song by describing it, and does nothing else. You can add your own ONNX heads for the two sound models under `models/<sound model>/heads/<type>/`, then name their outputs in Research, Models (expert view); a sound model Nomarr doesn't know won't load, because each one needs its own audio settings in the code.
- **Custom Essentia build** — audio loading and preprocessing via a hardened Essentia fork. Corrupt files won't crash the application. This is why Docker-only is the supported path.
- **PostgreSQL + pgvector** — a separate database container (included in the compose file) stores all library, file, tag, scan, and ML metadata and the embedding vectors.

---

## Before you deploy

Let's be honest about what you're getting into:

- **Docker only.** That's the supported path. If you want to run it bare-metal, you're on your own (we use a custom Essentia build for audio loading, and there's a LOT of pinned dependencies).
- **GPU strongly recommended.** CPU inference works, but you'll be waiting a while. CUDA (NVIDIA GPUs) makes this practical for large libraries.
- **Beta means beta.** It works. It's useful. You may be the first to hit something; please [report it](https://github.com/xiaden/nomarr/issues).

---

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

Open `http://localhost:8356` and log in with the generated admin password (printed once, on first start). The compose file also starts the PostgreSQL container Nomarr needs. That gets you running. The **[Getting Started guide](docs/user/getting_started.md)** has the full walkthrough — GPU setup, reverse proxy, first scan.

### Local development setup

Running Nomarr from source (contributing, not just deploying) uses uv as the sole
Python package/environment manager:

```bash
uv sync --locked
```

That creates/synchronizes the workspace `.venv` with the locked `dev` + CPU ONNX
dependency set from `pyproject.toml` and `uv.lock`. The base image pins uv 0.14.0;
any uv from 0.12.13 up reads the lockfile. See
**[CONTRIBUTING.md](CONTRIBUTING.md)** for the full contributor setup.

> **Unsupported install routes.** `pip install .`, `uv pip install .`, and
> `uv pip install -r pyproject.toml` are **not** supported. They cannot select
> uv's default dependency group, so they produce an application with no ONNX
> runtime. Use `uv sync --locked`.

### Docker image tags

If you pull published images from GHCR instead of building locally, use these tags:

- `ghcr.io/xiaden/nomarr:latest` — newest stable release (tagged `vX.Y.Z`); until 1.0.0 is out, its newest release candidate
- `ghcr.io/xiaden/nomarr:X.Y.Z` — pinned stable release (also `:X.Y` and `:vX.Y.Z`)
- `ghcr.io/xiaden/nomarr:X.Y.Z-<suffix>` — pre-release build (from a `vX.Y.Z-<suffix>` tag)
- `ghcr.io/xiaden/nomarr:sha-<commit>` — commit-specific image for an exact build
- `ghcr.io/xiaden/nomarr:preview` and `:develop` — moving tags, set only by a manual publish

Once running, the API docs live at **`/docs`** (FastAPI's built-in OpenAPI UI).

### Web UI builds & CI gates

- **The web UI bundle is built by Docker, not committed.** The
  `dockerfile` builds `ui/` in a Node 26 stage (`npm ci` + `npm run build`) and
  copies the result into the image at `/app/nomarr/public_html/`. The generated
  tree (`nomarr/public_html/`) is gitignored and never checked in.
- **Source mode does not serve `ui/dist`.** When you run the backend from
  the checkout, it serves the SPA from `nomarr/public_html/` only — which is
  absent in a fresh checkout, so `/` returns a `Web UI not found` JSON 404 until
  populated. Develop against the Vite dev server (`cd ui && npm run dev`, which
  proxies `/api` to `NOMARR_API`, default `http://127.0.0.1:8356`), or mirror
  Docker by running `npm run build` and copying `ui/dist` into `nomarr/public_html/`.
  Production always ships via Docker. See CONTRIBUTING.md.
- **There is no pre-commit hook.** Lint/type/test/build enforcement runs in
  independent CI workflows: `backend-quality.yml` (ruff, ruff format, mypy,
  lint-imports, deptry), `backend-tests.yml` (pytest gate + ADR-042
  architecture-QC suite), `frontend-checks.yml` (API types current, `tsc`, Vitest, build of `ui/`),
  `docker-publish.yml` (image build/publish on `v*` release tags or manual dispatch),
  `e2e.yml` (manual-only), `docs-check.yml` (PR docs consistency), and
  `codeql.yml` (security gate on push→main, pull requests →main, and a weekly
  scheduled scan).

See **[CONTRIBUTING.md](CONTRIBUTING.md)** for the exact local commands that
mirror each gate.

---

## Documentation

### For users

- [Getting Started](docs/user/getting_started.md)
- [Deployment Guide](docs/user/deployment.md)
- [Home: the pipeline](docs/user/home.md)
- [Explore](docs/user/explore.md)
- [Playlists](docs/user/playlists.md)
- [Curate](docs/user/curate.md)
- [Research](docs/user/research.md)
- [Settings](docs/user/settings.md)
- [Navidrome Integration](docs/user/navidrome.md)
- [Lidarr Connection](docs/user/lidarr.md)
- [Playlist Import](docs/user/playlist_import.md)
- [Troubleshooting](docs/user/troubleshooting.md)

### For developers

- [Documentation Index](docs/index.md)
- [Architecture](docs/dev/architecture.md)
- [Specifications](docs/specifications/README.md): what Nomarr promises, and the tests that prove it
- [Domains](docs/dev/domains.md)
- [Workers](docs/dev/workers.md)
- [Migrations](docs/dev/migrations.md)
- [Vector Stores](docs/dev/vector-stores.md)

---

## Repository structure

 | Path | What's there |
 | ------ | ------ |
 | `nomarr/` | Python backend — interfaces, services, workflows, components, persistence |
 | `ui/` | React + TypeScript web UI |
 | `docker/` | Compose files, environment examples, deployment assets |
 | `docs/` | User and developer docs |
 | `tests/` | Backend tests |
 | `e2e/` | End-to-end tests |
 | `scripts/` | Build and dev tooling |

---

## What ends up in your files

Nomarr writes tags using the `nom:` namespace prefix:

```
nom:mood-strict = ["peppy", "party-like", "synth-like", "bright timbre"]
nom:mood-regular = ["peppy", "party-like", "synth-like", "bright timbre", "easy to dance to"]
nom:mood-loose = ["peppy", "party-like", "synth-like", "bright timbre", "easy to dance to", "has vocals"]
```

Aggregated mood tags combine predictions across multiple model heads into three tiers (strict ⊂ regular ⊂ loose). A head Nomarr ships no calibration for gets no mood tiers and no scores. Whether you get any of them depends on each library's write mode (Home → Write tags): `none` removes Nomarr's tags from the files, `minimal` (the setup default) writes the three mood tiers; `full` also writes each head's calibrated score as `nom:<label>` and is currently not selectable in the UI.

---

## Where this is going: a shared dataset

Nomarr started as an attempt to bring back what [AcousticBrainz](https://acousticbrainz.org/) set out to do: an open description of how music sounds, built by the people who own it. AcousticBrainz [closed in 2022](https://blog.metabrainz.org/2022/02/16/acousticbrainz-making-a-hard-decision-to-end-the-project/), partly because what it collected was not detailed enough to train better models on.

Nomarr already keeps the detail that was missing: what its models heard every few seconds of each song. The plan is to let people pool it, so that the mood models can be improved with more music than one person owns.

**Nothing of this exists in 1.0, and Nomarr sends us nothing.** It only contacts the services you connect (Navidrome, Lidarr), Spotify and Deezer when you import a playlist, and Wikipedia and Wikidata for the description of a genre.

When sharing arrives:

- It is off until you turn it on, and Nomarr works the same without it.
- It would share each song's audio fingerprint, its embeddings (the numbers the models make from the sound) and its music tags such as artist, title and genre. Never audio, file names or folder names.
- The page where you turn it on will show what is sent, and the terms the data is shared under, before anything leaves your server.

Thoughts and objections are welcome in [Discussions](https://github.com/xiaden/nomarr/discussions), better now than after it is built.

---

## Contributing

Contributions welcome. Read **[CONTRIBUTING.md](CONTRIBUTING.md)** first.

- [Issues](https://github.com/xiaden/nomarr/issues)
- [Discussions](https://github.com/xiaden/nomarr/discussions)

---

## Credits

Built with:

- **[Essentia](https://essentia.upf.edu/)** — Audio loading and preprocessing, by the Music Technology Group, Universitat Pompeu Fabra
- **[ONNX Runtime](https://onnxruntime.ai/)** — ML inference engine
- **[FastAPI](https://fastapi.tiangolo.com/)** — Python web framework
- **[PostgreSQL](https://www.postgresql.org/)** — Relational database

---

## License

Nomarr is free software under the **[GNU Affero General Public License v3.0 or later](LICENSE)**. Nomarr is built for people who self-host their music, not for companies: anyone who runs Nomarr, changed or not, as a service for others must give those users the complete source of what they run, under the same licence.

The analysis models are the Essentia models by the Music Technology Group, Universitat Pompeu Fabra, licensed **[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)**: they may not be used commercially without a licence from the MTG. Every third-party licence is listed in [NOTICE](NOTICE).
