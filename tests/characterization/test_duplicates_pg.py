"""Duplicate evidence, reviewed pairs and removal on real PostgreSQL."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.helpers.constants.musicbrainz import MB_RECORDING_TAG
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    ChromaprintValue,
    LibraryIdentity,
    SongRemoval,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.time_helper import now_ms
from nomarr.workflows.library.remove_duplicate_songs_wf import remove_duplicate_songs_workflow

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]

REC = "b9ad642e-b012-41c7-b72a-42cf4911f9ff"
FP = "AQAD" + "x" * 300


@pytest.fixture
def library(db, tmp_path: Path):
    for lib in db.library.list_libraries():
        db.library.remove_library(lib)
    lib = db.library.create_library(Library(name="DupLib", root_path=str(tmp_path)))
    identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    names = ["a.flac", "b.opus", "c.opus", "d.opus", "e.mp3"]
    for name in names:
        (tmp_path / name).write_bytes(b"x" * 100)
    songs = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path=str(tmp_path / name),
                scan=SongScanUpdate(
                    normalized_path=name, file_size=100, modified_time=now_ms().value, duration_seconds=200.0
                ),
            )
            for name in names
        ]
    )
    yield lib, identity, {s.normalized_path: s for s in songs}
    for lib_ in db.library.list_libraries():
        db.library.remove_library(lib_)


@pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
def test_evidence_groups_by_recording_id_and_identical_fingerprint(db, library) -> None:
    _, _, songs = library
    for name in ("a.flac", "b.opus"):
        db.library.replace_song_tags(
            songs[name], [SongTagAssignment(name=MB_RECORDING_TAG, value=REC, namespace="default", source="file")]
        )
    for name in ("c.opus", "d.opus"):
        db.library.set_chromaprint(songs[name], ChromaprintValue(value=FP, provenance="test"))
    # Same first 120 characters, different tail: a candidate that the full comparison rejects.
    db.library.set_chromaprint(songs["e.mp3"], ChromaprintValue(value=FP[:200] + "y" * 100, provenance="test"))

    evidence = db.library.duplicates.exact_evidence()

    by_kind = {g.kind: {s.normalized_path for s in g.songs} for g in evidence}
    assert by_kind == {"recording": {"a.flac", "b.opus"}, "fingerprint": {"c.opus", "d.opus"}}
    facts = db.library.duplicates.song_facts([songs["a.flac"], songs["e.mp3"]])
    assert facts[songs["a.flac"]].recording_id == REC
    assert facts[songs["a.flac"]].file_size == 100
    assert facts[songs["e.mp3"]].recording_id is None


@pytest.mark.spec("20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro")
def test_reviewed_pairs_are_stored_forgotten_and_go_with_a_removed_song(db, library) -> None:
    _, _, songs = library
    a, b, c = songs["a.flac"], songs["b.opus"], songs["c.opus"]
    duplicates = db.library.duplicates
    assert duplicates.dismiss_pairs([(a, b), (b, c)]) == 2
    assert duplicates.dismiss_pairs([(b, a)]) == 0  # the same pair, either order
    assert duplicates.dismissed_pairs([a, b, c]) == {frozenset({a, b}), frozenset({b, c})}
    assert duplicates.dismissed_pairs([a, c]) == set()

    db.library.remove_song(SongRemoval(song_identity=c))
    assert duplicates.dismissed_pairs([a, b]) == {frozenset({a, b})}
    assert duplicates.forget_dismissals([a]) == 1
    assert duplicates.dismissed_pairs([a, b]) == set()


@pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
def test_removal_deletes_the_named_files_and_their_records_only(db, library, tmp_path: Path) -> None:
    _, _, songs = library
    (tmp_path / "c.opus").chmod(0o644)
    result = remove_duplicate_songs_workflow(db, songs["a.flac"], [songs["b.opus"], songs["c.opus"]])
    assert result.removed == 2 and result.failed == ()
    assert not (tmp_path / "b.opus").exists() and not (tmp_path / "c.opus").exists()
    assert (tmp_path / "a.flac").exists()
    assert db.library.get_song(songs["b.opus"]) is None
    assert db.library.get_song(songs["a.flac"]) is not None


@pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
def test_a_file_already_gone_is_reported_and_its_record_stays_for_the_next_scan(db, library, tmp_path: Path) -> None:
    _, _, songs = library
    (tmp_path / "d.opus").unlink()
    result = remove_duplicate_songs_workflow(db, songs["a.flac"], [songs["d.opus"]])
    assert result.removed == 0
    assert "already gone" in result.failed[0][1]
    assert db.library.get_song(songs["d.opus"]) is not None


@pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
def test_a_removed_copys_season_mark_passes_to_the_kept_song(db, library, tmp_path: Path) -> None:
    _, _, songs = library
    db.seasonal.set_marks([songs["b.opus"]], season="christmas", status="confirmed", source="tag", reason="genre")

    result = remove_duplicate_songs_workflow(db, songs["a.flac"], [songs["b.opus"]])

    assert result.removed == 1
    assert db.seasonal.list_confirmed() == {songs["a.flac"]: "christmas"}
    db.seasonal.set_marks([songs["a.flac"]], season=None, status=None, source=None)


@pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
def test_the_same_relative_path_in_two_libraries_keeps_its_own_facts(
    db, library, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The fixture removes the second library too."""
    _, _, songs = library
    root = tmp_path_factory.mktemp("other")
    lib = db.library.create_library(Library(name="OtherLib", root_path=str(root)))
    identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    (other,) = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path=str(root / "a.flac"),
                scan=SongScanUpdate(
                    normalized_path="a.flac", file_size=7, modified_time=now_ms().value, duration_seconds=10.0
                ),
            )
        ]
    )
    for song, title in ((songs["a.flac"], "One"), (other, "Two")):
        db.library.replace_song_tags(
            song, [SongTagAssignment(name="title", value=title, namespace="default", source="file")]
        )

    facts = db.library.duplicates.song_facts([songs["a.flac"], other, songs["b.opus"]])

    assert {(f.title, f.file_size) for f in facts.values()} == {("One", 100), ("Two", 7), ("", 100)}
    assert facts[other].title == "Two"
