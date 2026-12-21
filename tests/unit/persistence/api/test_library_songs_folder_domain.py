"""Persistence facade tests for the domain folder + library-scoped song surface.

These use repository doubles (``MagicMock``) — no real database — and prove the
hard domain boundary (ADR-032/041/043) for ``LibrarySongsDb``:

- folder intents accept a ``Library`` natural key and a ``LibraryFolder`` value;
  folder row ids / ``parent_id`` / ``library_id`` never cross the facade;
- ``parent_path`` is resolved to a storage ``parent_id`` *internally*;
- folder replacement (``replace_library_folders``) is path-stable so songs keep
  their folder linkage;
- library-scoped song methods accept a ``Library`` and resolve its storage id
  internally, returning domain ``Song`` values (no song/library ids leak).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder
from nomarr.helpers.dto.repo_dto import LibraryFolderRow, LibraryRow, SongRow
from nomarr.persistence.api.library_songs import LibrarySongsDb


def _library_row(**overrides: object) -> LibraryRow:
    base = {
        "id": 7,
        "library_uuid": "00000000-0000-0000-0000-000000000007",
        "name": "main",
        "path": "/music",
        "library_type": "music",
        "auto_tag": 0,
        "auto_curate": 0,
        "watch_mode": "off",
        "file_write_mode": "full",
        "created_at": 100,
        "updated_at": 200,
    }
    return LibraryRow(**{**base, **overrides})


def _folder_row(**overrides: object) -> LibraryFolderRow:
    base = {
        "id": 41,
        "library_id": 7,
        "parent_id": None,
        "path": "Album",
        "name": "Album",
        "mtime": 5000,
        "file_count": 3,
        "last_scanned_at": 6000,
    }
    return LibraryFolderRow(**{**base, **overrides})


def _song_row(**overrides: object) -> SongRow:
    base = {
        "id": 11,
        "library_id": 7,
        "folder_id": 41,
        "path": "Album/track.mp3",
        "normalized_path": "album/track.mp3",
        "file_size": 1024,
        "modified_time": 5000,
        "duration_seconds": 200.0,
        "chromaprint": None,
        "needs_tagging": True,
        "is_valid": True,
        "tagged": False,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": 6000,
        "created_at": 7000,
    }
    return SongRow(**{**base, **overrides})


def _make_songs(
    *,
    song_repo: MagicMock | None = None,
    folder_repo: MagicMock | None = None,
    library_repo: MagicMock | None = None,
) -> tuple[LibrarySongsDb, MagicMock, MagicMock, MagicMock]:
    song_repo = song_repo or MagicMock()
    folder_repo = folder_repo or MagicMock()
    library_repo = library_repo or MagicMock()
    songs = LibrarySongsDb(
        session=MagicMock(),
        song_repo=song_repo,
        folder_repo=folder_repo,
        song_state_repo=MagicMock(),
        song_hydration_repo=MagicMock(),
        library_repo=library_repo,
    )
    return songs, song_repo, folder_repo, library_repo


def _main_library() -> Library:
    return Library(
        library_uuid="00000000-0000-0000-0000-000000000007",
        name="main",
        root_path="/music",
        is_enabled=True,
        watch_mode="off",
        file_write_mode="full",
        library_auto_write=False,
        created_at=100,
        updated_at=200,
    )


def _folder(**overrides: object) -> LibraryFolder:
    base = {
        "path": "Album",
        "name": "Album",
        "parent_path": None,
        "mtime": 5000,
        "file_count": 3,
        "last_scanned_at": 6000,
    }
    return LibraryFolder(**{**base, **overrides})


# ── folder reads (row → domain, no id leaks) ───────────────────────────────


@pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
@pytest.mark.unit
def test_get_folder_uses_library_relative_natural_identity() -> None:
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.get_folder_by_path = MagicMock(return_value=_folder())

    result = songs.get_folder(_main_library(), "Album")

    assert result == _folder()
    folder_repo.get_folder_by_path.assert_called_once_with(7, "Album")


@pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
@pytest.mark.unit
def test_list_folders_forwards_domain_values_without_ids() -> None:
    # ``FolderRepository.list_folders_for_library`` performs the row→domain
    # mapping; the facade forwards domain ``LibraryFolder`` values
    # unchanged and resolves the natural key. Raw ``LibraryFolderRow`` values
    # never reach the caller.
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.list_folders_for_library = MagicMock(return_value=[_folder()])

    result = songs.list_folders_for_library(_main_library())

    assert len(result) == 1
    folder = result[0]
    assert isinstance(folder, LibraryFolder)
    assert folder.path == "Album"
    assert folder.name == "Album"
    assert folder.mtime == 5000
    assert folder.file_count == 3
    assert folder.last_scanned_at == 6000
    # storage ids never cross the boundary
    assert not hasattr(folder, "id")
    assert not hasattr(folder, "parent_id")
    assert not hasattr(folder, "library_id")
    library_repo.get_library_by_uuid.assert_called_once_with("00000000-0000-0000-0000-000000000007")
    folder_repo.list_folders_for_library.assert_called_once_with(7)


# ── folder writes (domain → storage payload, FK resolved internally) ───────


@pytest.mark.spec("20261221-102010-persistence-reports-a-missing-library-song-scan-folder-or-tag-per-call-s")
@pytest.mark.unit
def test_replace_library_folder_raises_when_path_missing() -> None:
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.get_folder_id_by_path = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        songs.replace_library_folder(_main_library(), "Missing", _folder(path="Missing"))


@pytest.mark.spec("20261221-102010-persistence-reports-a-missing-library-song-scan-folder-or-tag-per-call-s")
@pytest.mark.unit
def test_remove_library_folder_is_noop_when_missing() -> None:
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.get_folder_id_by_path = MagicMock(return_value=None)

    songs.remove_library_folder(_main_library(), "Missing")

    folder_repo.remove_library_folder.assert_not_called()


# ── library-scoped song reads (Library key → domain Song) ──────────────────


@pytest.mark.spec("20261221-061057-songs-are-the-canonical-library-entity-and-persistence-domain-vocabulary")
@pytest.mark.unit
def test_list_songs_resolves_library_and_returns_domain_songs() -> None:
    songs, song_repo, _, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    song_repo.list_songs = MagicMock(return_value=[_song_row()])

    result = songs.list_songs(_main_library(), limit=100)

    song_repo.list_songs.assert_called_once_with(7, limit=100, with_chromaprint=True)
    assert len(result) == 1
    assert result[0].path == "Album/track.mp3"
    assert not hasattr(result[0], "song_id")  # generated songs.id stays persistence-private
    library_repo.get_library_by_uuid.assert_called_once_with("00000000-0000-0000-0000-000000000007")


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_list_library_songs_by_chromaprint_defaults_limit_to_50() -> None:
    """The bounded chromaprint listing caps at 50 candidates when no limit is given."""
    songs, song_repo, _, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    song_repo.list_songs_by_chromaprint = MagicMock(return_value={"songs": [], "complete": True})

    songs.list_library_songs_by_chromaprint(_main_library(), "abc")

    song_repo.list_songs_by_chromaprint.assert_called_once_with(7, "abc", limit=50)


@pytest.mark.spec("20261221-102010-persistence-reports-a-missing-library-song-scan-folder-or-tag-per-call-s")
@pytest.mark.unit
def test_library_scoped_song_raises_when_library_unknown() -> None:
    songs, _, _, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        songs.list_songs(_main_library())
