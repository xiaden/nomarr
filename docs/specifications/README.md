# Specifications

What Nomarr promises and the choices behind it. A requirement holds for the whole application. An
intent is a requirement on code that exists only because this is Nomarr. A specification is a way of
meeting one of these that is not obvious or is easily undone by mistake. Every automated test names one
and quotes the sentence it proves; a test that does not fails the run (see `tests/TEST_STRUCTURE.md`).

These files are written by `scripts/tools/export_specs.py` from Large Luigi, where the records are kept.
Change a record there, not here. Older design decisions are in `artifacts/decisions/`; the ASR numbers
they mention belong to requirements that these replaced.

| File | Records |
|---|---|
| [Requirements](requirements.md) | 41 |
| [Playlists and Navidrome](playlists.md) | 35 |
| [Research](research.md) | 10 |
| [Curate: tags, formats, duplicates, Lidarr](curate.md) | 80 |
| [Search, similarity and the library map](explore.md) | 25 |
| [Analysis and calibration](analysis.md) | 35 |
| [Library, scans and files](library.md) | 29 |
| [Workers and background jobs](workers.md) | 16 |
| [The web pages](interface.md) | 6 |
| [API, sign-in and settings](api.md) | 10 |
| [Storage](storage.md) | 5 |
| [Build, release and tests](build.md) | 4 |
