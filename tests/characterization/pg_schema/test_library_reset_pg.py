"""The library data reset on PostgreSQL: what it clears, what it keeps, and that it is all-or-nothing.

The reset truncates its tables, so it runs against the real database; a rolled-back
session per test leaves no residue.
"""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import func, insert, select, text

from nomarr.helpers.constants.db_batches import LIBRARY_CLEAR_LOCK_TIMEOUT_MS
from nomarr.helpers.exceptions import RetryableDatabaseError
from nomarr.helpers.time_helper import internal_ms
from nomarr.persistence.database import library_reset_repo
from nomarr.persistence.database.app_repo import CALIBRATION_META_KEYS
from nomarr.persistence.database.library_reset_repo import LibraryResetRepo
from nomarr.persistence.models.calibration_history import CalibrationHistory
from nomarr.persistence.models.calibration_state import CalibrationState
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.health import Health
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.library_folder import LibraryFolder
from nomarr.persistence.models.library_map import LibraryMapLayout, LibraryMapPoint
from nomarr.persistence.models.library_scan import LibraryScan
from nomarr.persistence.models.lidarr_notice import LidarrNotice
from nomarr.persistence.models.lidarr_request import LidarrRequest
from nomarr.persistence.models.meta import Meta
from nomarr.persistence.models.ml_embedding_stream import MlEmbeddingStream
from nomarr.persistence.models.ml_model import MlModel
from nomarr.persistence.models.ml_model_output import MlModelOutput
from nomarr.persistence.models.ml_output_stream import MlOutputStream
from nomarr.persistence.models.pipeline_state import PipelineState
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_duplicate_dismissal import SongDuplicateDismissal
from nomarr.persistence.models.song_state import SongState
from nomarr.persistence.models.song_state_assignment import SongStateAssignment
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.models.worker_claim import WorkerClaim

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_LIBRARY_NAMES = count(1)

# Tables the reset must fully clear.
_CLEARED_TABLES = {
    "embeddings": Embedding.__table__,
    "ml_output_streams": MlOutputStream.__table__,
    "pipeline_states": PipelineState.__table__,
    "song_tags": SongTag.__table__,
    "song_state_assignments": SongStateAssignment.__table__,
    "songs": Song.__table__,
    "library_folders": LibraryFolder.__table__,
    "tags": Tag.__table__,
    "library_scans": LibraryScan.__table__,
    "ml_embedding_streams": MlEmbeddingStream.__table__,
    "calibration_states": CalibrationState.__table__,
    "calibration_history": CalibrationHistory.__table__,
    "library_map_layouts": LibraryMapLayout.__table__,
    "library_map_points": LibraryMapPoint.__table__,
    "song_duplicate_dismissals": SongDuplicateDismissal.__table__,
    "lidarr_requests": LidarrRequest.__table__,
}

# Tables the reset must leave untouched (boundary preservation).
_PRESERVED_TABLES = {
    "libraries": Library.__table__,
    "ml_models": MlModel.__table__,
    "ml_model_outputs": MlModelOutput.__table__,
    "worker_health": Health.__table__,
    "worker_claims": WorkerClaim.__table__,
    "song_states": SongState.__table__,
    "lidarr_notices": LidarrNotice.__table__,
}


def _count(session: Session, table) -> int:
    """Return the current row count of *table*."""
    return int(session.execute(select(func.count()).select_from(table)).scalar_one())


def _insert_pk(session: Session, stmt) -> int:
    """Execute an INSERT and return its autoincrement primary key."""
    result = session.execute(stmt)
    return int(cast("Any", result).inserted_primary_key[0])


def _seed_library(session: Session, path: str = "/reset/lib") -> int:
    return _insert_pk(
        session,
        insert(Library).values(
            name=f"Reset Lib {next(_LIBRARY_NAMES)}",
            path=path,
            library_type="music",
            auto_curate=0,
            created_at=1000,
            updated_at=1000,
        ),
    )


def _seed_song(session: Session, library_id: int, folder_id: int | None, path: str) -> int:
    return _insert_pk(
        session,
        insert(Song).values(
            library_id=library_id,
            folder_id=folder_id,
            path=path,
            normalized_path=path,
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
        ),
    )


def _seed_state(session: Session, library_id: int, state_key: str) -> None:
    session.execute(
        insert(PipelineState).values(
            library_id=library_id,
            state_key=state_key,
            state_data={"state": "idle"},
            updated_at=1000,
        )
    )


def _seed_scan(session: Session, library_id: int, *, status: str = "in_progress") -> None:
    session.execute(
        insert(LibraryScan).values(
            library_id=library_id,
            scan_type="full",
            status=status,
            started_at=1000,
            heartbeat_at=None,
            finished_at=None,
            files_found=0,
            files_processed=0,
            error=None,
        )
    )


def _seed_embedding(session: Session, song_id: int, backbone_id: str) -> None:
    session.execute(
        insert(Embedding).values(
            song_id=song_id,
            backbone_id=backbone_id,
            embed_dim=2,
            embedding=[0.1, 0.2],
            model_suite_hash="suite",
            created_at=1000,
            updated_at=1000,
        ),
    )


def _seed_full_world(session: Session) -> tuple[int, int]:
    """Seed a library with songs, folders, ML data, state/tags, and scans.

    Also seeds a second *empty* library (no songs) that still carries
    pipeline-state and scan rows. Returns ``(populated_library_id,
    empty_library_id)``.
    """
    lib_id = _seed_library(session)

    parent_id = _insert_pk(
        session,
        insert(LibraryFolder).values(library_id=lib_id, parent_id=None, path="/reset/lib/album", name="album"),
    )
    child_id = _insert_pk(
        session,
        insert(LibraryFolder).values(
            library_id=lib_id,
            parent_id=parent_id,
            path="/reset/lib/album/disc1",
            name="disc1",
        ),
    )

    song_a = _seed_song(session, lib_id, child_id, "/reset/lib/album/disc1/a.mp3")
    song_b = _seed_song(session, lib_id, None, "/reset/lib/b.mp3")

    # Two tags, assigned to songs A and B respectively.
    tag_a = _insert_pk(session, insert(Tag).values(namespace="nom", name="artist", value="One"))
    tag_b = _insert_pk(session, insert(Tag).values(namespace="nom", name="artist", value="Two"))
    session.execute(insert(SongTag).values(song_id=song_a, tag_id=tag_a, confidence=0.9, source="ml", created_at=1000))
    session.execute(insert(SongTag).values(song_id=song_b, tag_id=tag_b, confidence=0.8, source="ml", created_at=1000))

    # One canonical song-state row (preserved) plus edges for both songs.
    state_id = _insert_pk(session, insert(SongState).values(name="reset-test-state", description=None))
    session.execute(insert(SongStateAssignment).values(song_id=song_a, state_id=state_id, created_at=1000))
    session.execute(insert(SongStateAssignment).values(song_id=song_b, state_id=state_id, created_at=1000))

    # Multiple backbones across songs (embedding cardinality per song/backbone).
    _seed_embedding(session, song_a, "backbone-a")
    _seed_embedding(session, song_a, "backbone-b")
    _seed_embedding(session, song_b, "backbone-a")

    # Output streams: two for song A, one for song B (multi-row single delete).
    for idx, out_id in enumerate(["out_1", "out_2"]):
        session.execute(
            insert(MlOutputStream).values(
                song_id=song_a,
                output_id=out_id,
                output_index=idx,
                values=[0.1, 0.2, 0.3],
                created_at=1000,
            )
        )
    session.execute(
        insert(MlOutputStream).values(
            song_id=song_b,
            output_id="out_3",
            output_index=0,
            values=[0.4, 0.5],
            created_at=1000,
        )
    )

    # Pipeline-state + scan rows for the populated library.
    _seed_state(session, lib_id, "scan_state")
    _seed_state(session, lib_id, "ml_state")
    _seed_scan(session, lib_id)

    # Preserved ML registry, calibration, health, and claims rows.
    session.execute(
        insert(MlModel).values(
            id="model-suite-hash",
            model_type="classifier",
            backbone_id="backbone-a",
            enabled=1,
            created_at=1000,
            updated_at=1000,
            path=None,
            backbone=None,
            head_type=None,
            model_stem=None,
            output_count=1,
            fully_configured=0,
            is_known=0,
            source="discovered",
            head_release_date=None,
            embedder_release_date=None,
            registered_at=None,
        )
    )
    session.execute(
        insert(MlModelOutput).values(
            output_id="out_1",
            model_id="model-suite-hash",
            output_data={"label": "x"},
            created_at=1000,
            output_index=0,
            label=None,
            fully_labeled=0,
        )
    )
    session.execute(
        insert(CalibrationState).values(model_id="model-suite-hash", state_data={"cal": 1}, updated_at=1000)
    )
    session.execute(
        insert(CalibrationHistory).values(
            model_id="model-suite-hash", event="recalibrated", data={"k": 1}, created_at=1000
        )
    )
    for key in (*CALIBRATION_META_KEYS, "config"):
        session.execute(insert(Meta).values(key=key, value={"value": "1"}))
    session.execute(insert(WorkerClaim).values(worker_id="w1", key="claim_1", value={"song": song_a}, claimed_at=1000))
    session.execute(insert(Health).values(worker_id="w1", status="healthy", last_seen=1000))

    # Embedding stream row referencing a song that will be cleared; it goes with the song.
    session.execute(
        insert(MlEmbeddingStream).values(
            song_id=song_a,
            backbone_id="backbone-a",
            n_patches=1,
            embed_dim=1,
            patch_seconds=2.0,
            hop_seconds=1.5,
            embeddings=b"\x00\x01",
            loudness_db=b"\x00\x01",
            created_at=1000,
        )
    )

    # Library map (a layout and a point per song), a reviewed duplicate pair, a Lidarr request for a song
    # path (cleared) and a Lidarr folder notice (preserved).
    session.execute(
        insert(LibraryMapLayout).values(
            backbone_id="backbone-a",
            algorithm="pca",
            params={"k": 1.0},
            basis=b"\x00",
            origin_x=0.0,
            origin_y=0.0,
            scale=1.0,
            space_origin_x=0.0,
            space_origin_y=0.0,
            space_origin_z=0.0,
            space_scale=1.0,
            built_count=2,
            placed_count=2,
            vector_count=2,
            vector_updated_ms=1000,
            built_at_ms=1000,
            revision=1,
        )
    )
    for song_id in (song_a, song_b):
        session.execute(
            insert(LibraryMapPoint).values(
                song_id=song_id, backbone_id="backbone-a", x=0.5, y=0.5, space_x=0.5, space_y=0.5, space_z=0.5
            )
        )
    session.execute(
        insert(SongDuplicateDismissal).values(
            song_a_id=min(song_a, song_b), song_b_id=max(song_a, song_b), created_at=1000
        )
    )
    session.execute(
        insert(LidarrRequest).values(
            library_uuid="00000000-0000-0000-0000-000000000001",
            normalized_path="b.mp3",
            album_id=1,
            outcome="searching",
            detail=None,
            requested_at=1000,
        )
    )
    session.execute(insert(LidarrNotice).values(folder="/reset/lib", queued_at=1000, attempts=0, next_try_at=1000))

    # Empty library (no songs) that still owns pipeline-state + scan rows.
    empty_lib_id = _seed_library(session, "/reset/empty")
    _seed_state(session, empty_lib_id, "scan_state")
    _seed_scan(session, empty_lib_id, status="pending")

    return lib_id, empty_lib_id


@pytest.mark.integration
@pytest.mark.requires_database
class TestLibraryResetRepoReset:
    """End-to-end clear/preserve boundary of the atomic reset aggregate."""

    @pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
    @pytest.mark.proves("It preserves the configured libraries, the ML model registry and outputs, other settings")
    def test_successful_reset_clears_targets_and_preserves_boundary(self, pg_session) -> None:
        """Full reset clears every target table and preserves every boundary table."""
        _seed_full_world(pg_session)
        before = {name: _count(pg_session, tbl) for name, tbl in _PRESERVED_TABLES.items()}

        repo = LibraryResetRepo(pg_session)
        repo.reset_library_data()

        for name, tbl in _CLEARED_TABLES.items():
            assert _count(pg_session, tbl) == 0, f"table '{name}' was not cleared"
        for name, count_before in before.items():
            assert _count(pg_session, _PRESERVED_TABLES[name]) == count_before, (
                f"preserved table '{name}' lost rows during reset"
            )
        # The calibration bookkeeping goes with the calibration; other settings stay.
        assert set(pg_session.execute(select(Meta.key)).scalars()) == {"config"}

    @pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
    @pytest.mark.proves("output streams and vectors (also for libraries with no songs)")
    def test_empty_library_pipeline_state_and_scans_removed(self, pg_session) -> None:
        """A library with no songs still loses its pipeline-state and scan rows."""
        libraries_before = _count(pg_session, Library.__table__)
        empty_lib_id = _seed_library(pg_session, "/reset/empty-only")
        _seed_state(pg_session, empty_lib_id, "scan_state")
        _seed_scan(pg_session, empty_lib_id)

        repo = LibraryResetRepo(pg_session)
        repo.reset_library_data()

        # The library itself survives the reset...
        assert _count(pg_session, Library.__table__) == libraries_before + 1
        # ...but its pipeline state and scan records do not.
        assert _count(pg_session, PipelineState.__table__) == 0
        assert _count(pg_session, LibraryScan.__table__) == 0

    @pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
    @pytest.mark.proves("Repeating it is harmless")
    def test_reset_is_idempotent(self, pg_session) -> None:
        """Calling reset twice leaves the boundary intact and tables clear."""
        libraries_before = _count(pg_session, Library.__table__)
        _seed_full_world(pg_session)
        repo = LibraryResetRepo(pg_session)
        repo.reset_library_data()
        repo.reset_library_data()

        for tbl in _CLEARED_TABLES.values():
            assert _count(pg_session, tbl) == 0
        assert _count(pg_session, Library.__table__) == libraries_before + 2


@pytest.mark.integration
@pytest.mark.requires_database
class TestLibraryResetRepoAtomicity:
    """Mid-operation failures roll the whole reset back — no partial success."""

    @pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
    @pytest.mark.proves("the session stays usable for a retry after a failure")
    def test_a_failure_after_the_truncate_restores_every_table(self, pg_session, monkeypatch) -> None:
        """The last step (calibration meta keys) fails after the tables were emptied: all of it comes back."""
        _seed_full_world(pg_session)
        repo = LibraryResetRepo(pg_session)

        def _boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("injected mid-reset failure")

        monkeypatch.setattr(library_reset_repo, "delete", _boom)
        with pytest.raises(RuntimeError, match="injected mid-reset failure"):
            repo.reset_library_data()

        for name, tbl in _CLEARED_TABLES.items():
            assert _count(pg_session, tbl) > 0, f"table '{name}' lost rows after a failed reset (partial success)"
        for tbl in _PRESERVED_TABLES.values():
            assert _count(pg_session, tbl) > 0

        monkeypatch.undo()
        # The session is still usable: a clean retry commits the full clear.
        repo.reset_library_data()
        for tbl in _CLEARED_TABLES.values():
            assert _count(pg_session, tbl) == 0

    @pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
    @pytest.mark.spec("20261221-192532-no-database-operation-overloads-the-database-1-s-per-statement-1-s-per-r")
    @pytest.mark.proves("no row lock is held longer than 1 s, with 0.5 s the target")
    def test_a_clear_that_cannot_get_its_locks_gives_up_and_changes_nothing(self, pg_session, pg_engine) -> None:
        """Another transaction reading songs: the clear stops waiting after the limit instead of queueing queries."""
        _seed_full_world(pg_session)
        repo = LibraryResetRepo(pg_session)
        with pg_engine.connect() as other:
            other.begin()
            other.execute(text("LOCK TABLE songs IN ACCESS SHARE MODE"))
            started = internal_ms().value
            with pytest.raises(RetryableDatabaseError):
                repo.reset_library_data()
            waited = internal_ms().value - started
            other.rollback()

        assert waited < LIBRARY_CLEAR_LOCK_TIMEOUT_MS + 1000
        for name, tbl in _CLEARED_TABLES.items():
            assert _count(pg_session, tbl) > 0, f"table '{name}' lost rows after a refused reset"
