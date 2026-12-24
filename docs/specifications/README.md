# Specifications

What Nomarr promises and the choices behind it. A requirement is a condition that holds across the
application. An intent says what must hold on certain paths and why. A specification is a choice of
approach that could have been different. Every automated test names one of these and quotes the sentence
it proves; a test that does not fails the run (see `tests/TEST_STRUCTURE.md`).

These files are written by `scripts/tools/export_specs.py` from Large Luigi, where the records are kept.
Change a record there, not here. Older design decisions are in `artifacts/decisions/`; the ASR numbers
they mention belong to requirements that these replaced.

| File | Records |
|---|---|
| [Requirements](requirements.md) | 85 |
| [Playlists and Navidrome](playlists.md) | 63 |
| [Research](research.md) | 18 |
| [Curate: tags, formats, duplicates, Lidarr](curate.md) | 115 |
| [Search, similarity and the library map](explore.md) | 55 |
| [Analysis and calibration](analysis.md) | 53 |
| [Library, scans and files](library.md) | 81 |
| [Workers and background jobs](workers.md) | 35 |
| [The web pages](interface.md) | 15 |
| [API, sign-in and settings](api.md) | 15 |
| [Storage](storage.md) | 14 |
| [Build, release and tests](build.md) | 13 |
