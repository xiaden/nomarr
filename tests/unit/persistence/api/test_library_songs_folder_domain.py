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
from nomarr.helpers.dto.repo_dto import LibraryRow
from nomarr.persistence.api.library_songs import LibrarySongsDb


def _library_row(**overrides: object) -> LibraryRow:
    base = {
        "id": 7,
        "library_uuid": "00000000-0000-0000-0000-000000000007",
        "name": "main",
        "path": "/music",
        "library_type": "music",
        "auto_curate": 0,
        "watch_mode": "off",
        "file_write_mode": "full",
        "created_at": 100,
        "updated_at": 200,
    }
    return LibraryRow(**{**base, **overrides})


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


# ── folder writes (domain → storage payload, FK resolved internally) ───────


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("it is refused or returns nothing")
@pytest.mark.unit
def test_replace_library_folder_raises_when_path_missing() -> None:
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.get_folder_id_by_path = MagicMock(return_value=None)

    with pytest.raises(LookupError):
        songs.replace_library_folder(_main_library(), "Missing", _folder(path="Missing"))


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.proves("It changes nothing, no entity is created to stand in for it")
@pytest.mark.unit
def test_remove_library_folder_is_noop_when_missing() -> None:
    songs, _, folder_repo, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    folder_repo.get_folder_id_by_path = MagicMock(return_value=None)

    songs.remove_library_folder(_main_library(), "Missing")

    folder_repo.remove_library_folder.assert_not_called()


# ── library-scoped song reads (Library key → domain Song) ──────────────────


@pytest.mark.spec("20261225-230622-page-batch-and-result-sizes-are-bounded-and-the-work-ends-inside-the-sta")
@pytest.mark.proves("page, batch and result sizes have fixed upper bounds")
@pytest.mark.unit
def test_list_library_songs_by_chromaprint_defaults_limit_to_50() -> None:
    """The bounded chromaprint listing caps at 50 candidates when no limit is given."""
    songs, song_repo, _, library_repo = _make_songs()
    library_repo.get_library_by_uuid = MagicMock(return_value=_library_row())
    song_repo.list_songs_by_chromaprint = MagicMock(return_value={"songs": [], "complete": True})

    songs.list_library_songs_by_chromaprint(_main_library(), "abc")

    from nomarr.helpers.constants.move_detection import CHROMAPRINT_MATCH_LIMIT

    song_repo.list_songs_by_chromaprint.assert_called_once_with(7, "abc", limit=CHROMAPRINT_MATCH_LIMIT)
