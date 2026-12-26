"""Unit tests for SongRepository."""

from __future__ import annotations

from itertools import count
from unittest.mock import MagicMock

import pytest
from sqlalchemy import insert, update
from sqlalchemy.exc import IntegrityError

from nomarr.helpers.exceptions import DatabaseStateError, DuplicateEntityError
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song

_LIBRARY_NAMES = count(1)


def _create_library(session) -> int:
    """Helper: insert a library row and return its id."""
    r = session.execute(
        insert(Library).values(
            name=f"Song Lib {next(_LIBRARY_NAMES)}",
            path="/song/lib",
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        )
    )
    return r.inserted_primary_key[0]


def _create_song(session, library_id: int, path: str = "/music/test.mp3", normalized_path: str | None = None) -> int:
    """Helper: insert a song row and return its id."""
    r = session.execute(
        insert(Song).values(
            library_id=library_id,
            folder_id=None,
            path=path,
            normalized_path=normalized_path if normalized_path is not None else path,
            file_size=1024,
            modified_time=1000,
            duration_seconds=180,
            chromaprint=None,
            needs_tagging=1,
            tagged=0,
            calibration_hash=None,
            write_claimed_by=None,
            last_tagged_at=None,
            scanned_at=1000,
            created_at=1000,
        )
    )
    return r.inserted_primary_key[0]


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestSongRepository:
    """Tests for SongRepository CRUD and query methods."""

    # ── basic CRUD ──────────────────────────────────────────────

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("A path alone names a song only when one library holds it.")
    def test_get_song_by_path_unscoped_returns_none_for_duplicate_path(self, pg_session) -> None:
        """An ambiguous path must not select an arbitrary library's song."""
        first_library_id = _create_library(pg_session)
        second_library_id = _create_library(pg_session)
        _create_song(pg_session, first_library_id, "/music/duplicate.mp3")
        _create_song(pg_session, second_library_id, "/music/duplicate.mp3")
        repo = SongRepository(pg_session)

        result = repo.get_song_by_path_unscoped("/music/duplicate.mp3")

        assert result is None

    # ── filtered queries ────────────────────────────────────────

    @pytest.mark.spec("20261225-230622-requests-read-only-the-columns-they-need")
    @pytest.mark.proves("requests read only the columns they need")
    def test_list_songs_can_leave_out_chromaprints(self, pg_session) -> None:
        """with_chromaprint=False reads no fingerprint; every other field is still there.

        A format job must not hold every song's ~1.7 KB fingerprint for its whole run without using
        it.
        """
        lib_id = _create_library(pg_session)
        song_id = _create_song(pg_session, lib_id, "/music/printed.flac")
        pg_session.execute(update(Song).where(Song.id == song_id).values(chromaprint="AQADtErCpNMWIfwD"))
        repo = SongRepository(pg_session)

        (light,) = repo.list_songs(lib_id, with_chromaprint=False)
        (full,) = repo.list_songs(lib_id)

        assert light["chromaprint"] is None
        assert full["chromaprint"] == "AQADtErCpNMWIfwD"
        assert {k: v for k, v in light.items() if k != "chromaprint"} == {
            k: v for k, v in full.items() if k != "chromaprint"
        }

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.proves("belongs to the same library")
    def test_list_songs_by_chromaprint_is_library_scoped_and_limited(self, pg_session) -> None:
        """list_songs_by_chromaprint returns only the library's rows for the
        fingerprint, capped by ``limit``.

        The foreign-library colliding row is inserted FIRST so it has the lowest
        primary key. The query orders by id and truncates, so a missing library
        filter would place that foreign row inside the bounded window and break
        the ``limit``/``library_id``/``id`` assertions below.
        """
        lib_a = _create_library(pg_session)
        lib_b = _create_library(pg_session)
        repo = SongRepository(pg_session)
        # Insert the foreign-library collision first: lowest id, so it sits at
        # the front of the id-ordered window if the library filter is absent.
        other_id = _create_song(pg_session, lib_b, "/music/b-cp.mp3")
        repo.update_song(other_id, {"chromaprint": "shared"})
        # A distinct fingerprint in the same library must not match either.
        distinct_id = _create_song(pg_session, lib_a, "/music/a-distinct.mp3")
        repo.update_song(distinct_id, {"chromaprint": "other"})
        lib_a_ids = []
        for i in range(4):
            sid = _create_song(pg_session, lib_a, f"/music/a-cp{i}.mp3")
            repo.update_song(sid, {"chromaprint": "shared"})
            lib_a_ids.append(sid)

        result = repo.list_songs_by_chromaprint(lib_a, "shared", limit=2)

        assert len(result["songs"]) == 2
        assert not result["complete"]
        assert all(row["library_id"] == lib_a for row in result["songs"])
        assert {row["id"] for row in result["songs"]} <= set(lib_a_ids)
        assert all(row["chromaprint"] == "shared" for row in result["songs"])

        # A limit larger than the in-library match count must return exactly the
        # 4 in-library rows, never the foreign collision or the distinct row.
        unbounded = repo.list_songs_by_chromaprint(lib_a, "shared", limit=10)
        assert len(unbounded["songs"]) == len(lib_a_ids) == 4
        assert unbounded["complete"]
        assert {row["id"] for row in unbounded["songs"]} == set(lib_a_ids)
        assert all(row["library_id"] == lib_a for row in unbounded["songs"])

    @pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
    @pytest.mark.proves("when the list of candidates is cut short no move is declared at all")
    def test_list_songs_by_chromaprint_reports_truncation_beyond_nominal_window(self, pg_session) -> None:
        """More same-fingerprint rows than the nominal window: the repository returns
        exactly ``limit`` rows and marks the population incomplete so callers never
        treat a deterministic first window as the whole candidate set."""
        lib_id = _create_library(pg_session)
        repo = SongRepository(pg_session)
        for i in range(51):
            sid = _create_song(pg_session, lib_id, f"/music/cp-many-{i}.mp3")
            repo.update_song(sid, {"chromaprint": "many"})

        result = repo.list_songs_by_chromaprint(lib_id, "many", limit=50)

        assert len(result["songs"]) == 50
        assert result["complete"] is False

        # A population at or below the nominal bound is reported complete.
        exact = repo.list_songs_by_chromaprint(lib_id, "many", limit=51)
        assert len(exact["songs"]) == 51
        assert exact["complete"] is True

    @pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
    @pytest.mark.proves("A read over songs or tags is scoped to the requested library")
    def test_list_songs_for_folder_handles_root_and_library_scope(self, pg_session) -> None:
        """Folder queries should include root files and exclude other libraries."""
        lib_id = _create_library(pg_session)
        other_lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/root.mp3", "root.mp3")
        _create_song(pg_session, lib_id, "/music/folder/nested.mp3", "folder/nested.mp3")
        _create_song(pg_session, other_lib_id, "/music/other-root.mp3", "other-root.mp3")
        repo = SongRepository(pg_session)

        result = repo.list_songs_for_folder(lib_id, "")

        assert [song["normalized_path"] for song in result] == ["root.mp3"]
        assert [song["normalized_path"] for song in repo.list_songs_for_folder(lib_id, ".")] == ["root.mp3"]

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("Percent, underscore and backslash are ordinary characters in searches")
    def test_list_songs_for_folder_escapes_like_wildcards(self, pg_session) -> None:
        """Folder wildcard characters should be matched literally."""
        lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/100%_complete/file1.mp3", "100%_complete/file1.mp3")
        _create_song(pg_session, lib_id, "/music/100Xacomplete/file2.mp3", "100Xacomplete/file2.mp3")
        repo = SongRepository(pg_session)

        result = repo.list_songs_for_folder(lib_id, "100%_complete")

        assert [song["path"] for song in result] == ["/music/100%_complete/file1.mp3"]

    @pytest.mark.spec("20261225-230648-a-filter-or-folder-listing-returns-exactly-what-was-asked-for")
    @pytest.mark.proves("A folder lists its own songs, or those of its subfolders too when asked.")
    def test_list_songs_in_exact_folder_returns_direct_members_only(self, pg_session) -> None:
        """Exact-folder returns direct members only while the recursive read includes nested rows."""
        lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/folder/file1.mp3", "folder/file1.mp3")
        _create_song(pg_session, lib_id, "/music/folder/nested/deep.mp3", "folder/nested/deep.mp3")
        repo = SongRepository(pg_session)

        exact = repo.list_songs_in_exact_folder(lib_id, "folder")
        recursive = repo.list_songs_for_folder(lib_id, "folder")

        assert {s["normalized_path"] for s in exact} == {"folder/file1.mp3"}
        # Pins the contract difference: the subtree read still returns the nested row.
        assert {s["normalized_path"] for s in recursive} == {"folder/file1.mp3", "folder/nested/deep.mp3"}

    @pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
    @pytest.mark.proves("A read over songs or tags is scoped to the requested library")
    def test_list_songs_in_exact_folder_handles_root_and_library_scope(self, pg_session) -> None:
        """Root/dot queries return root-level direct members and exclude other libraries."""
        lib_id = _create_library(pg_session)
        other_lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/root.mp3", "root.mp3")
        _create_song(pg_session, lib_id, "/music/folder/nested.mp3", "folder/nested.mp3")
        _create_song(pg_session, other_lib_id, "/music/other-root.mp3", "other-root.mp3")
        repo = SongRepository(pg_session)

        assert [song["normalized_path"] for song in repo.list_songs_in_exact_folder(lib_id, "")] == ["root.mp3"]
        assert [song["normalized_path"] for song in repo.list_songs_in_exact_folder(lib_id, ".")] == ["root.mp3"]

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("Percent, underscore and backslash are ordinary characters in searches")
    def test_list_songs_in_exact_folder_escapes_like_wildcards(self, pg_session) -> None:
        """Wildcard characters match literally and nested rows are excluded."""
        lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/100%_complete/file1.mp3", "100%_complete/file1.mp3")
        _create_song(pg_session, lib_id, "/music/100%_complete/sub/x.mp3", "100%_complete/sub/x.mp3")
        _create_song(pg_session, lib_id, "/music/100Xacomplete/file2.mp3", "100Xacomplete/file2.mp3")
        repo = SongRepository(pg_session)

        result = repo.list_songs_in_exact_folder(lib_id, "100%_complete")

        assert [song["path"] for song in result] == ["/music/100%_complete/file1.mp3"]

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("Percent, underscore and backslash are ordinary characters in searches")
    def test_list_songs_in_exact_folder_escapes_backslash(self, pg_session) -> None:
        """A literal backslash in the folder name is matched literally, not as LIKE's escape char."""
        lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/a\\b/track.mp3", "a\\b/track.mp3")
        _create_song(pg_session, lib_id, "/music/ab/track.mp3", "ab/track.mp3")
        repo = SongRepository(pg_session)

        result = repo.list_songs_in_exact_folder(lib_id, "a\\b")

        assert [song["normalized_path"] for song in result] == ["a\\b/track.mp3"]

    @pytest.mark.spec("20261222-034755-song-listings-and-tag-searches-return-every-match-from-the-library-asked")
    @pytest.mark.proves("A read over songs or tags is scoped to the requested library")
    def test_list_songs_after_normalized_path_is_library_scoped(self, pg_session) -> None:
        """A page never leaks rows from another library."""
        lib_id = _create_library(pg_session)
        other_lib_id = _create_library(pg_session)
        _create_song(pg_session, lib_id, "/music/a.mp3", "a.mp3")
        _create_song(pg_session, other_lib_id, "/music/b.mp3", "b.mp3")
        repo = SongRepository(pg_session)

        page = repo.list_songs_after_normalized_path(lib_id, after_normalized_path=None, limit=10)

        assert [song["normalized_path"] for song in page] == ["a.mp3"]

    @pytest.mark.spec("20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi")
    @pytest.mark.proves("a rescan keeps what Nomarr already computed")
    def test_rescan_upsert_keeps_tag_time(self, pg_session) -> None:
        """A scan entry carries no tag time; the rescan must not blank it."""
        lib_id = _create_library(pg_session)
        song_id = _create_song(pg_session, lib_id, "/music/known.mp3", "known.mp3")
        repo = SongRepository(pg_session)
        repo.update_song(song_id, {"last_tagged_at": 5000})

        repo.upsert_songs_for_library(
            lib_id,
            [
                {
                    "path": "/music/known.mp3",
                    "normalized_path": "known.mp3",
                    "file_size": 2048,
                    "modified_time": 2000,
                    "duration_seconds": None,
                    "last_tagged_at": None,
                }
            ],
        )

        song = repo.get_song_by_path_unscoped("/music/known.mp3")
        assert song is not None
        assert song["file_size"] == 2048
        assert song["modified_time"] == 2000
        assert song["last_tagged_at"] == 5000

    @pytest.mark.spec("20261226-115950-a-changed-file-s-length-is-taken-from-the-file-as-it-is-now")
    @pytest.mark.proves(
        "A scan that finds another size or modified time drops it unless it measured the new file itself, "
        "and reading the tags fills it in again."
    )
    @pytest.mark.parametrize(
        ("size_change", "time_change", "measured", "after_scan", "after_reading_tags"),
        [
            (0, 0, None, 180, 180),  # an unchanged file keeps its length
            (1, 0, None, None, 240),
            (0, 1, None, None, 240),
            (1, 1, 239.5, 239.5, 239.5),
        ],
    )
    def test_rescan_takes_the_length_of_a_changed_file_again(
        self,
        pg_session,
        size_change: int,
        time_change: int,
        measured: float | None,
        after_scan: float | None,
        after_reading_tags: float,
    ) -> None:
        lib_id = _create_library(pg_session)
        song_id = _create_song(pg_session, lib_id, "/music/known.mp3", "known.mp3")
        repo = SongRepository(pg_session)
        before = repo.get_song_by_path_unscoped("/music/known.mp3")
        assert before is not None

        repo.upsert_songs_for_library(
            lib_id,
            [
                {
                    "path": "/music/known.mp3",
                    "normalized_path": "known.mp3",
                    "file_size": before["file_size"] + size_change,
                    "modified_time": before["modified_time"] + time_change,
                    "duration_seconds": measured,
                }
            ],
        )

        scanned = repo.get_song_by_path_unscoped("/music/known.mp3")
        assert scanned is not None
        assert scanned["duration_seconds"] == after_scan
        repo.set_duration_if_unset(song_id, 240)
        read = repo.get_song_by_path_unscoped("/music/known.mp3")
        assert read is not None
        assert read["duration_seconds"] == after_reading_tags


def _move_payload(
    *,
    path: str,
    normalized_path: str,
    file_size: int = 4321,
    modified_time: int = 8765,
    duration_seconds: float | None = 223.5,
    scanned_at: int = 5555,
) -> dict:
    """A canonical move payload mirroring the atomic-fields shape."""
    return {
        "path": path,
        "normalized_path": normalized_path,
        "file_size": file_size,
        "modified_time": modified_time,
        "duration_seconds": duration_seconds,
        "scanned_at": scanned_at,
    }


@pytest.mark.unit
@pytest.mark.integration
@pytest.mark.requires_database
class TestMoveSongAtomic:
    """``SongRepository.move_song`` single-statement atomicity on PostgreSQL.

    The row is addressed by its source locator ``(library_id,
    source_normalized_path)`` (ADR-048); PostgreSQL enforces the unique
    constraints (``uq_songs_library_path``, ``uq_songs_library_norm_path``)
    declared on the ORM model and the single-``UPDATE`` semantics, so
    in-place all-field success, stale/missing source no-ops, uniqueness
    rollback (reported as ``DuplicateEntityError``), and no-partial-row-state
    are provable here.
    """

    @pytest.mark.spec("20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi")
    @pytest.mark.proves("a change to one kind of data leaves the others alone")
    def test_move_does_not_touch_unrelated_columns(self, pg_session) -> None:
        """A concurrent write to an unrelated column (e.g. chromaprint) is never
        clobbered by a move: the single UPDATE writes only the atomic columns."""
        lib_id = _create_library(pg_session)
        song_id = _create_song(pg_session, lib_id, "/music/a.mp3")
        repo = SongRepository(pg_session)
        # Simulate a separate writer having set an unrelated column.
        repo.update_song(song_id, {"chromaprint": "cp-123", "tagged": 1})
        baseline = repo.get_song(song_id)
        assert baseline is not None

        repo.move_song(lib_id, "/music/a.mp3", _move_payload(path="/music/z.mp3", normalized_path="z.mp3"))

        row = repo.get_song(song_id)
        assert row is not None
        for col in (
            "library_id",
            "folder_id",
            "chromaprint",
            "needs_tagging",
            "tagged",
            "calibration_hash",
            "write_claimed_by",
            "last_tagged_at",
            "created_at",
        ):
            assert row[col] == baseline[col], f"move must not overwrite '{col}'"

    @pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
    @pytest.mark.proves(
        "A path collision, a file changed during conversion or any failed step leaves the original in place"
    )
    def test_path_uniqueness_conflict_leaves_original_row_unchanged(self, pg_session) -> None:
        lib_id = _create_library(pg_session)
        song_a = _create_song(pg_session, lib_id, "/music/a.mp3")
        _create_song(pg_session, lib_id, "/music/b.mp3")
        repo = SongRepository(pg_session)
        before = repo.get_song(song_a)
        assert before is not None

        with pytest.raises(DuplicateEntityError):
            repo.move_song(lib_id, "/music/a.mp3", _move_payload(path="/music/b.mp3", normalized_path="b.mp3"))

        # The move rolled back completely — no partial row state.
        after = repo.get_song(song_a)
        assert after is not None
        for col in (
            "path",
            "normalized_path",
            "file_size",
            "modified_time",
            "duration_seconds",
            "scanned_at",
        ):
            assert after[col] == before[col], f"'{col}' must roll back on uniqueness conflict"

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("its library's UUID and its normalized library-relative path")
    def test_cross_library_path_collision_is_not_a_conflict(self, pg_session) -> None:
        """Uniqueness is scoped to (library_id, path): moving within the row's own
        library only conflicts with a sibling in THAT library."""
        lib1 = _create_library(pg_session)
        lib2 = _create_library(pg_session)
        _create_song(pg_session, lib1, "/music/a.mp3")
        # A same-path song in a different library does NOT block the move.
        _create_song(pg_session, lib2, "/music/b.mp3")

        repo = SongRepository(pg_session)
        assert repo.move_song(lib1, "/music/a.mp3", _move_payload(path="/music/b.mp3", normalized_path="b.mp3")) is True


@pytest.mark.unit
class TestMoveSongPersistenceBoundary:
    """Failure injection at the repo/session boundary: a failure either
    at statement execution (unique conflict) or at the final
    ``commit`` propagates out of ``move_song`` with the single statement never
    partially applied."""

    def _repo(self, session) -> SongRepository:
        return SongRepository(session)

    @pytest.mark.spec("20261225-230623-one-user-intent-is-one-persistence-call-that-completes-or-fails-as-a-who")
    @pytest.mark.proves("One user intent is one persistence call that completes or fails as a whole")
    def test_statement_execution_failure_aborts_before_commit(self) -> None:
        session = MagicMock()
        session.execute.side_effect = IntegrityError("stmt", {}, Exception("dup"))
        repo = self._repo(session)

        with pytest.raises(DatabaseStateError):
            repo.move_song(7, "/music/a.mp3", _move_payload(path="/music/z.mp3", normalized_path="z.mp3"))

        session.commit.assert_not_called()
