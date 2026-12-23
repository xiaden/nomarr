<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/nomarr-mark-dark.svg" />
    <img src="docs/assets/nomarr-mark-light.svg" alt="Nomarr logo: a record with a bite taken out of it" width="112" />
  </picture>
</p>

# Nomarr

**The interesting part between raw audio files and actually usable discovery data.**

Nomarr analyzes your music library with ML models and writes the results back into your files as tags. Not into some proprietary database that disappears when you switch tools. Your files. Your metadata. Portable forever.

> **Alpha software** — breaking changes happen, forward-only migrations, back up before upgrading.

---

## Why Nomarr?

Most music analysis tools do one of two things: index your library into a database you can't take anywhere, or dump CSVs that require a data science degree to actually use.

Nomarr writes directly into your audio files. Genre predictions, mood tags, BPM, key — it all lives in standard metadata fields your music player already knows how to read. Scan once, use everywhere. Rescan when you want. The tags stay with your library.

Supports all common audio formats except WMA.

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
 | 30k songs | Nomarr, 2 workers, 2080 Ti | ~8 hours |
 | 30k songs | Audiomuse, CPU only (default) | 56+ hours |

GPU inference isn't optional if you value your time.

---

## What it looks like

The web UI has seven areas. Six are tabs in the top bar; Settings is the gear at its right end:

- **Home** — what is happening and what to do next; the first-run setup lives here until you add a library
- **Pipeline** — add libraries, scan, watch analysis progress, write tags into files
- **Explore** — search your music, describe a sound in words and get matching songs, find similar-sounding tracks, see collection-level stats, and wander a zoomable map of the whole library where songs that sound alike sit together
- **Playlists** — smart playlists, mood mixes, song paths (a playlist that walks from one song to another), song alchemy (a mix steered toward songs to add and away from songs to subtract), playlist import (Spotify/Deezer), Navidrome connection
- **Curate** — check genres against how songs sound (songs that don't sound like their genre, genres a song probably has, small genres that could fold into bigger ones), rename/merge/split/remove any tag value, edit one song, convert the library to one format and bitrate (e.g. Opus 160k; deletes the originals and flags low-quality songs on a Re-acquire list), clean format-specific tags, review seasonal songs (Christmas, Halloween) that Nomarr suggests and keep the ones you confirm out of everyday mixes
- **Research** — calibration, comparisons, moods, embeddings, models: how the tagging works under the hood
- **Settings** — configuration, API key, maintenance (clean old `nom:` tags, re-measure GPU memory, restart), licences. A switch in the top bar toggles Simple and Expert mode; every area is reachable in both.

<p align="center"><img src="docs/screenshots/motion.gif" alt="Short recording: switching between areas, opening a song and the explanation of its moods" width="720"></p>

| | |
| --- | --- |
| ![Pipeline: one library mid-way through writing tags, with the read, analyse, calibrate and write steps](docs/screenshots/pipeline.png) | ![Explore: a song's moods by tier, with the table that explains why it got them](docs/screenshots/explore.png) |
| **Pipeline** | **Explore** |
| ![Curate: genre suggestions per album, with the sound check behind each](docs/screenshots/curate.png) | ![Playlists: a smart playlist built from two rules, with the matching songs](docs/screenshots/playlists.png) |
| **Curate** (Genres) | **Playlists** |
| ![Home: the next step and a library writing tags](docs/screenshots/home.png) | ![Research: calibration and the score spread of each model head](docs/screenshots/research.png) |
| **Home** | **Research** |
| ![Explore in the light theme](docs/screenshots/light.png) | ![Explore on a phone](docs/screenshots/phone.png) |
| **Light theme** | **On a phone** |

---

## Features

- **Scan & tag** — analyze audio with ONNX-accelerated ML, write results to file metadata
- **Safe rescanning & move detection** — a file is treated as changed when either its modified time or its size differs, so edits that preserve the timestamp are still caught; and move detection refuses automatic relocation whenever the candidate match set was truncated, so a live duplicate is never repointed
- **File watching** — per-library modes (`off` / `event` / `poll`); the setup dialog turns on `poll`, and libraries created through the API start `off`
- **Calibration** — tune model output before applying it across your collection
- **Vector search** — find similar tracks, find songs from a description (text search, from a separate model that Nomarr's image downloads; songs analysed before it existed get their vectors from a background run that waits while analysis has work), explore your library by audio similarity, or on the library map (a 2-D layout of every song's embedding, kept current by Nomarr)
- **Navidrome integration** — not just playlist export, but real integration:
  - **Instant mix** — songs that sound like the one you are playing (through the Navidrome plugin)
  - **Smart playlist builder** — tag-based rules, downloaded as `.nsp` files that Navidrome keeps up to date
  - **Personal and mood-mix playlists** — built by the plugin from your listening history and from each song's moods
- **Lidarr connection (optional, off by default)** — tells Lidarr about files a conversion renames so it does not see them missing, and sends songs from Curate's Re-acquire list to Lidarr for a lossless copy; see [Lidarr](docs/user/lidarr.md)
- **Playlist import** — pull Spotify or Deezer playlists into local M3U files with fuzzy matching
- **Tag curation** — fix genre and other tag values in bulk, and convert your library to a single format and bitrate
- **MusicBrainz IDs & duplicates** — reads the MusicBrainz IDs your files already carry (shown on each song, used first when matching imported playlists), and lists songs held more than once by recording ID, audio fingerprint and sound; you choose which copy to keep, and nothing is removed automatically
- **Full web UI** — Home, Pipeline, Explore, Playlists, Curate, Research, Settings
- **API access** — session auth for the UI, API keys for automation; failed logins are throttled (see `NOMARR_TRUSTED_PROXIES` in `docs/user/deployment.md`)

---

## Under the hood

For the technically curious:

- **Dual embedding models** — out of the box, every song gets processed by TWO different embedding models. BYO models supported with proper folder structure.
- **Custom Essentia build** — audio loading and preprocessing via a hardened Essentia fork. Corrupt files won't crash the application. This is why Docker-only is the supported path.
- **PostgreSQL + pgvector** — a separate database container (included in the compose file) stores all library, file, tag, scan, and ML metadata and the embedding vectors.

---

## Before you deploy

Let's be honest about what you're getting into:

- **Docker only.** That's the supported path. If you want to run it bare-metal, you're on your own (we use a custom Essentia build for audio loading, and there's a LOT of pinned dependencies).
- **GPU strongly recommended.** CPU inference works, but you'll be waiting a while. CUDA (NVIDIA GPUs) makes this practical for large libraries.
- **Alpha means alpha.** It works. It's useful. It will also change.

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

- `ghcr.io/xiaden/nomarr:latest` — newest stable release (tagged `vX.Y.Z`)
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
- [The Pipeline](docs/user/pipeline.md)
- [Curate](docs/user/curate.md)
- [Navidrome Integration](docs/user/navidrome.md)
- [Lidarr Connection](docs/user/lidarr.md)
- [Playlist Import](docs/user/playlist_import.md)
- [Troubleshooting](docs/user/troubleshooting.md)

### For developers

- [Documentation Index](docs/index.md)
- [Architecture](docs/dev/architecture.md)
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

Aggregated mood tags combine predictions across multiple model heads into three confidence tiers (strict ⊂ regular ⊂ loose). Mood tiers need a calibration: without one, nothing is written. Whether you get any of them depends on each library's write mode (Pipeline → Library controls): `none` removes Nomarr's tags from the files, `minimal` (the setup default) writes the three mood tiers; `full` also writes each head's calibrated score as `nom:<label>` and is currently not selectable in the UI.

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
