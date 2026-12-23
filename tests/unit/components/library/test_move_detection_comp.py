"""Tests for ``nomarr.components.library.move_detection_comp``.

Move detection is bounded and persistence-backed. ``detect_move_for_new_file``
computes the new file's chromaprint, asks persistence for the bounded,
library-scoped candidate set sharing that fingerprint, filters candidates (self,
same locator, duration tolerance, still-present source) and returns a
:class:`FileMove` only when exactly one absent survivor remains — zero or many
yields ``None``. ``relocate_song`` builds exactly one complete ``SongPathUpdate``
addressed by the source ``SongIdentity`` and reports whether it committed.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.move_detection_comp import (
    FileMove,
    detect_move_for_new_file,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_dataclass import ChromaprintSongMatches, Song
from nomarr.helpers.fs_contract import canonicalize

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence
    from pathlib import Path

_COMPONENT = "nomarr.components.library.move_detection_comp"


def make_db() -> MagicMock:
    """Build a mocked facade ``Database`` with sub-facades."""
    db = MagicMock()
    db.library = MagicMock()
    db.app = MagicMock()
    db.ml = MagicMock()
    return db


def _new_file_entry(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "path": "D:/Music/new/song.flac",
        "normalized_path": "new/song.flac",
        "file_size": 1000,
        "modified_time": 2000,
        "duration_seconds": 180.0,
    }
    base.update(overrides)
    return base


def _song(
    path: str,
    normalized_path: str,
    duration_seconds: float | None = 180.0,
) -> Song:
    """Build the semantic ``Song`` a chromaprint candidate lookup returns."""
    return Song(
        path=path,
        normalized_path=normalized_path,
        file_size=1000,
        modified_time=2000,
        duration_seconds=duration_seconds,
        chromaprint="cp-candidate",
        needs_tagging=False,
        is_valid=True,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


_LIBRARY = Library(library_uuid="45064f6d-d92e-5179-ad4d-6a15c1354737", name="main", root_path="/music")
_LIBRARY_IDENTITY = LibraryIdentity(
    library_uuid="45064f6d-d92e-5179-ad4d-6a15c1354737", name="main", root_path="/music"
)


@contextmanager
def _patched_detection(candidates: Sequence[Song]) -> Iterator[MagicMock]:
    """Patch chromaprint decode and the bounded DB candidate lookup."""
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library") as mock_build,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file") as mock_chromaprint,
        patch(f"{_COMPONENT}.find_move_candidates_by_chromaprint") as mock_candidate,
    ):
        mock_build.return_value.is_valid.return_value = True
        mock_chromaprint.return_value = ("abc123", None)
        mock_candidate.return_value = ChromaprintSongMatches(songs=tuple(candidates), complete=True)
        yield mock_candidate


def _detect(
    entry: dict[str, object],
    candidates: Sequence[Song],
    *,
    source_present: bool = False,
) -> FileMove | None:
    with _patched_detection(candidates):
        return detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: source_present)


# ─────────────────────────────────────────────────────────────────────────
# song_identity_for
# ─────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────
# detect_move_for_new_file
# ─────────────────────────────────────────────────────────────────────────


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_skips_self_match() -> None:
    """A candidate whose physical path equals the new path is a re-scan self match."""
    entry = _new_file_entry()
    self_match = _song(path=str(entry["path"]), normalized_path="new/song.flac")

    assert _detect(entry, [self_match]) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_skips_same_locator_candidate() -> None:
    """A candidate whose normalized path equals the new entry's own locator is the
    same row, not a move."""
    entry = _new_file_entry()
    same_locator = _song(path="D:/Other/song.flac", normalized_path="new/song.flac")

    assert _detect(entry, [same_locator]) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_rejects_candidate_outside_duration_tolerance() -> None:
    """When both durations are known and differ by more than 1 s, the candidate is a
    fingerprint collision, not a relocation."""
    entry = _new_file_entry(duration_seconds=181.5)
    candidate = _song("D:/Music/old/song.flac", "old/song.flac", duration_seconds=180.0)

    assert _detect(entry, [candidate]) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_accepts_candidate_within_duration_tolerance() -> None:
    entry = _new_file_entry(duration_seconds=180.9)
    candidate = _song("D:/Music/old/song.flac", "old/song.flac", duration_seconds=180.0)

    result = _detect(entry, [candidate])

    # 0.9 s apart is inside the 1 s tolerance (the 1.5 s case above is refused).
    assert isinstance(result, FileMove)
    assert result.old_path == "D:/Music/old/song.flac"
    assert result.new_path == "D:/Music/new/song.flac"
    assert result.song_identity == SongIdentity(library=_LIBRARY_IDENTITY, normalized_path="old/song.flac")


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_excludes_candidate_whose_source_is_present() -> None:
    """A live source (present on disk) is never a relocation origin."""
    entry = _new_file_entry()
    candidate = _song("D:/Music/old/song.flac", "old/song.flac")

    assert _detect(entry, [candidate], source_present=True) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_returns_file_move_for_exactly_one_absent_survivor() -> None:
    entry = _new_file_entry()
    candidate = _song("D:/Music/old/song.flac", "old/song.flac")

    result = _detect(entry, [candidate])

    assert isinstance(result, FileMove)
    assert result.old_path == "D:/Music/old/song.flac"
    assert result.new_path == "D:/Music/new/song.flac"
    assert result.song_identity == SongIdentity(library=_LIBRARY_IDENTITY, normalized_path="old/song.flac")
    assert not hasattr(result, "song_id")
    assert result.chromaprint == "abc123"
    assert result.old_duration == 180.0
    assert result.new_duration == 180.0
    assert result.new_file_size == 1000
    assert result.new_modified_time == 2000


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_refuses_truncated_candidate_window() -> None:
    entry = _new_file_entry()
    visible_absent = _song("D:/Music/old/visible.flac", "old/visible.flac")
    outside_window_absent = _song("D:/Music/old/outside.flac", "old/outside.flac")

    with _patched_detection([visible_absent, outside_window_absent]) as mock_candidate:
        mock_candidate.return_value = ChromaprintSongMatches(songs=(visible_absent,), complete=False)
        result = detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: False)

    assert result is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_returns_none_for_ambiguous_multiple_survivors() -> None:
    entry = _new_file_entry()
    first = _song("D:/Music/old/a.flac", "old/a.flac")
    second = _song("D:/Music/old/b.flac", "old/b.flac")

    assert _detect(entry, [first, second]) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_returns_none_when_chromaprint_is_empty() -> None:
    entry = _new_file_entry()
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library") as mock_build,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", return_value=("", None)),
        patch(f"{_COMPONENT}.find_move_candidates_by_chromaprint") as mock_candidate,
    ):
        mock_build.return_value.is_valid.return_value = True
        assert detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: False) is None
    mock_candidate.assert_not_called()


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.unit
def test_detect_move_returns_none_when_library_path_invalid() -> None:
    """An unresolvable library-relative path is not decoded and never looked up."""
    entry = _new_file_entry()
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library") as mock_build,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file") as mock_chromaprint,
        patch(f"{_COMPONENT}.find_move_candidates_by_chromaprint") as mock_candidate,
    ):
        mock_build.return_value.is_valid.return_value = False
        mock_build.return_value.reason = "no library for path"
        result = detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: False)

    assert result is None
    mock_chromaprint.assert_not_called()
    mock_candidate.assert_not_called()


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_returns_none_when_chromaprint_decode_raises_oserror() -> None:
    """A corrupt/unreadable new file is a safe miss: no candidate lookup runs."""
    entry = _new_file_entry()
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library") as mock_build,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", side_effect=OSError("unreadable")),
        patch(f"{_COMPONENT}.find_move_candidates_by_chromaprint") as mock_candidate,
    ):
        mock_build.return_value.is_valid.return_value = True
        result = detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: False)

    assert result is None
    mock_candidate.assert_not_called()


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_returns_none_when_chromaprint_decode_raises_runtimeerror() -> None:
    """A decoder runtime failure on the new file is also a safe miss."""
    entry = _new_file_entry()
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library") as mock_build,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", side_effect=RuntimeError("decoder failed")),
        patch(f"{_COMPONENT}.find_move_candidates_by_chromaprint") as mock_candidate,
    ):
        mock_build.return_value.is_valid.return_value = True
        result = detect_move_for_new_file(entry, _LIBRARY, make_db(), source_present=lambda _song: False)

    assert result is None
    mock_candidate.assert_not_called()


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_skips_self_match_when_locator_absent() -> None:
    """The physical-path self-match guard fires independently of the same-locator
    guard: with no normalized locator on the entry, a candidate at the new file's
    own path must still be skipped (otherwise the row would move onto itself)."""
    entry = _new_file_entry(normalized_path=None)
    self_match = _song(path=str(entry["path"]), normalized_path="old/song.flac")

    assert _detect(entry, [self_match]) is None


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detect_move_accepts_candidate_with_unknown_duration() -> None:
    """When the candidate's duration is unknown the tolerance check is skipped and
    the candidate is still a valid relocation origin."""
    entry = _new_file_entry(duration_seconds=180.0)
    candidate = _song("D:/Music/old/song.flac", "old/song.flac", duration_seconds=None)

    result = _detect(entry, [candidate])

    assert isinstance(result, FileMove)
    assert result.old_duration is None
    assert result.new_duration == 180.0


# ─────────────────────────────────────────────────────────────────────────
# relocate_song
# ─────────────────────────────────────────────────────────────────────────


# ---------------------------------------------------------------------------
# Fingerprinting a folder's new files at once
#
# Spec: a fingerprint is a full decode (~250 ms; ~90% of a new file's scan time,
# measured 2026-11-16), so the scan fingerprints a folder's new files in
# parallel. Move handling must not change: a fingerprint depends only on file
# content, failures are the same safe misses as before, and detection given a
# precomputed fingerprint does exactly what it did when it computed one itself.
# ---------------------------------------------------------------------------


def _valid_library_path(raw_path: str, *_library: object, **_kw: object) -> MagicMock:
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.raw = raw_path
    return library_path


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_a_folders_new_files_are_fingerprinted_at_the_same_time() -> None:
    import threading

    from nomarr.components.library.move_detection_comp import fingerprint_new_files

    together = threading.Barrier(2, timeout=5)  # breaks unless two decodes overlap

    def decode(library_path: MagicMock) -> tuple[str, float | None]:
        together.wait()
        return f"fp:{library_path.raw}", None

    entries = [_new_file_entry(path="/music/a.flac"), _new_file_entry(path="/music/b.flac")]
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library", side_effect=_valid_library_path),
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", side_effect=decode),
    ):
        result = fingerprint_new_files(entries, _LIBRARY)

    assert result == {"/music/a.flac": "fp:/music/a.flac", "/music/b.flac": "fp:/music/b.flac"}


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_files_that_cannot_be_fingerprinted_are_misses_not_errors() -> None:
    from nomarr.components.library.move_detection_comp import fingerprint_new_files

    def build(raw_path: str, *library: object, **kw: object) -> MagicMock:
        library_path = _valid_library_path(raw_path, *library, **kw)
        library_path.is_valid.return_value = raw_path != "/music/outside.flac"
        library_path.reason = "no library for path"
        return library_path

    def decode(library_path: MagicMock) -> tuple[str, float | None]:
        if library_path.raw == "/music/corrupt.flac":
            raise RuntimeError("decoder failed")
        if library_path.raw == "/music/silent.flac":
            return "", None
        return "fp:ok", None

    entries = [
        _new_file_entry(path=p)
        for p in ("/music/ok.flac", "/music/outside.flac", "/music/corrupt.flac", "/music/silent.flac")
    ]
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library", side_effect=build),
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", side_effect=decode) as decoded,
    ):
        result = fingerprint_new_files(entries, _LIBRARY)

    assert result == {
        "/music/ok.flac": "fp:ok",
        "/music/outside.flac": None,
        "/music/corrupt.flac": None,
        "/music/silent.flac": None,
    }
    assert decoded.call_count == 3  # the invalid path is never decoded


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_detection_of_a_file_that_could_not_be_fingerprinted_looks_nothing_up() -> None:
    with _patched_detection([]) as candidates:
        result = detect_move_for_new_file(
            _new_file_entry(), _LIBRARY, make_db(), source_present=lambda _song: False, chromaprint=None
        )

    assert result is None
    candidates.assert_not_called()


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_the_scan_keeps_each_new_songs_own_fingerprint() -> None:
    """The scan fingerprints new files for move detection. The fingerprints are stored on the songs just
    added, paired by position, so that the ML worker does not decode and fingerprint every song again; a file
    that could not be fingerprinted gets none (the worker computes it).
    """
    from unittest.mock import MagicMock, call, patch

    from nomarr.components.library.move_detection_comp import store_new_file_fingerprints
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

    library = LibraryIdentity(library_uuid="00000000-0000-4000-8000-000000000001", name="m", root_path="/m")
    songs = [SongIdentity(library, "a.flac"), SongIdentity(library, "b.flac"), SongIdentity(library, "c.flac")]
    entries = [{"path": "/m/a.flac"}, {"path": "/m/b.flac"}, {"path": "/m/c.flac"}]
    db = MagicMock()
    with patch("nomarr.components.library.move_detection_comp.set_chromaprint") as store:
        count = store_new_file_fingerprints(
            db, songs, entries, {"/m/a.flac": "fa", "/m/b.flac": None, "/m/c.flac": "fc"}
        )

    assert count == 2
    assert store.call_args_list == [call(db, songs[0], "fa"), call(db, songs[2], "fc")]


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
def test_fingerprinting_a_folder_reads_no_library_list_and_canonicalises_the_root_once(tmp_path: Path) -> None:
    from nomarr.components.library.move_detection_comp import fingerprint_new_files

    root = tmp_path / "music"
    root.mkdir()
    library = Library(library_uuid="45064f6d-d92e-5179-ad4d-6a15c1354737", name="main", root_path=str(root))
    entries = [_new_file_entry(path=str(root / f"{n}.flac")) for n in range(5)]
    entries.append(_new_file_entry(path=str(tmp_path / "elsewhere" / "x.flac")))

    with (
        patch(f"{_COMPONENT}.canonicalize", wraps=canonicalize) as canon,
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", return_value=("fp", None)),
    ):
        result = fingerprint_new_files(entries, library)

    assert [result[e["path"]] for e in entries] == ["fp"] * 5 + [None]  # outside the root: a miss
    assert canon.call_count == 1  # root canonicalised once, not per file


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.unit
@pytest.mark.parametrize(("decoded_seconds", "is_move"), [(180.4, True), (240.0, False)])
def test_a_scanned_file_with_another_length_does_not_inherit_the_absent_row(
    decoded_seconds: float, is_move: bool
) -> None:
    """A scan entry has no duration; the fingerprint decode supplies it for the 1 s guard.

    A different edit sharing the fingerprinted opening (same first minute) must not take over
    the absent song's row, tags and ML results.
    """
    from nomarr.components.library.move_detection_comp import fingerprint_new_files

    entry = {
        "path": "/music/album-version.flac",
        "normalized_path": "album-version.flac",
        "file_size": 1,
        "modified_time": 2,
    }
    candidate = _song("/music/radio-edit.flac", "radio-edit.flac", duration_seconds=180.0)
    with (
        patch(f"{_COMPONENT}.build_library_path_in_library", side_effect=_valid_library_path),
        patch(f"{_COMPONENT}.compute_chromaprint_and_duration_for_file", return_value=("fp", decoded_seconds)),
    ):
        fingerprints = fingerprint_new_files([entry], _LIBRARY)
    with _patched_detection([candidate]):
        move = detect_move_for_new_file(
            entry, _LIBRARY, make_db(), source_present=lambda _song: False, chromaprint=fingerprints[entry["path"]]
        )

    assert entry["duration_seconds"] == decoded_seconds
    assert (move is not None) is is_move
