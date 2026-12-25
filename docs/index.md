# Nomarr

**Intelligent audio auto-tagging for your music library using state-of-the-art machine learning.**

> **Beta software.** Nomarr is in daily use but new to the public, so expect rough edges.
> Database migrations run on startup and only go forward. Back up before updating.

---

## What Is Nomarr?

Nomarr analyzes your music files with machine learning and writes mood tags directly into your MP3, M4A, FLAC, Ogg Vorbis and Opus files. It ignores every other file, including WAV, raw AAC, AIFF, WavPack, APE and WMA.

**Technology stack:**

- **ML Inference** — ONNX Runtime for fast, portable model execution (GPU-accelerated when available)
- **Audio Loading** — Custom Essentia build for audio decoding and mel spectrogram preprocessing
- **Database** — PostgreSQL with pgvector for metadata and embedding storage
- **Deployment** — Docker with optional GPU passthrough for production use

Perfect for organizing large libraries, discovering moods and genres, and enriching metadata for music servers like Navidrome.

---

## For Users

Get started with installation, configuration, and day-to-day usage:

- **[Getting Started](user/getting_started.md)** — Installation, configuration, and first-time setup
- **[Deployment Guide](user/deployment.md)** — Docker deployment, GPU setup, production configuration, image tags
- **[How Nomarr works](user/how_it_works.md)** — The models, everything it does, how fast it is, what ends up in your files
- **[Home](user/home.md)** — The pipeline: how files move through reading, analysis, search preparation and tag writing
- **[Explore](user/explore.md)** — Search your songs, see why they got their moods, find similar sounds
- **[Playlists](user/playlists.md)** — Smart playlists, mood mixes, and the Navidrome tab
- **[Curate](user/curate.md)** — Fix tags, check genres against the sound, convert formats, re-acquire list
- **[Research](user/research.md)** — Score charts, thresholds, blind experiments, embeddings, models
- **[Settings](user/settings.md)** — Configuration, API key, maintenance, licences
- **[Navidrome Integration](user/navidrome.md)** — Smart playlists and web UI integration
- **[Lidarr Connection](user/lidarr.md)** — Keep Lidarr informed, and ask it for better copies
- **[Playlist Import](user/playlist_import.md)** — Convert Spotify/Deezer playlists to M3U
- **[Troubleshooting](user/troubleshooting.md)** — Common problems and fixes
- **[The shared dataset plan](user/shared_dataset.md)** — What sharing could look like after 1.0

> **API Documentation.** Nomarr exposes interactive API docs via FastAPI's built-in Swagger UI.
> Once the server is running, visit **`/docs`** for the full endpoint reference.

---

## For Developers

Technical architecture and implementation details:

- **[Architecture Overview](dev/architecture.md)** — System design, layering, and dependency rules
- **[Specifications](specifications/README.md)** — The requirements Nomarr meets, the choices behind them, and the tests that prove each one
- **[Domains](dev/domains.md)** — Domain boundaries and responsibilities
- **[Workers & Lifecycle](dev/workers.md)** — Worker processes, health system, and lifecycle semantics
- **[Health System](dev/health.md)** — Health table invariants and state machine
- **[Naming Standards](dev/naming.md)** — Enforced naming conventions for services, methods, and DTOs
- **[Migrations](dev/migrations.md)** — Database migration system architecture and conventions
- **[Vector Stores](dev/vector-stores.md)** — Embedding storage and similarity search
- **[Versioning](dev/versioning.md)** — Model and tag versioning strategy
- **[QC System](dev/qc.md)** — Quality control tools, linting, and architecture enforcement

**Reference:**

- [Calibration and Mood Updates](dev/calibration-troubleshooting.md)
- [UI design](dev/ui-design.md)
- [Server File Picker](dev/server-file-picker.md)

---

## Links

- **Repository:** [github.com/xiaden/nomarr](https://github.com/xiaden/nomarr)
- **Issues:** [GitHub Issues](https://github.com/xiaden/nomarr/issues)
- **Contributing:** See [CONTRIBUTING.md](https://github.com/xiaden/nomarr/blob/main/CONTRIBUTING.md) in the repository root
