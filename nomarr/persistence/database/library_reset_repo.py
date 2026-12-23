"""LibraryResetRepo — repository-owned all-or-nothing global library reset.

Per ASR-0013/ASR-0014, ADR-046/047 and the library-reset persistence
repository reset choreography, a successful admin clear removes the
documented reset set (``embeddings``, ``ml_output_streams``,
``ml_embedding_streams``, ``song_mood_calibration_markers``, ``pipeline_states``,
``song_tags``, ``song_state_assignments``, ``songs``, ``library_folders``,
``tags``, ``library_scans``, ``library_map_points``, ``library_map_layouts``,
``song_duplicate_dismissals``, ``lidarr_requests``, ``calibration_states``, ``calibration_history`` and the
calibration version/last-run meta keys) while preserving configured ``libraries``,
model/model-output rows, health, and worker claims. Every table that
references ``songs`` goes with it; PostgreSQL would cascade them anyway. The Lidarr re-acquire
requests (keyed by library and song path, no foreign key) describe the songs that are gone, so they
go too; the Lidarr folder notices (``lidarr_notices``) stay: they name folders on disk Lidarr has yet
to be told about, which a library clear does not change.
Calibration goes too: it was computed from the songs that are gone, so keeping it
would calibrate a re-imported library against data that no longer exists.

The repository owns the whole aggregate: physical table enumeration, one
``TRUNCATE`` of the reset tables, foreign-key handling, and the single
transaction boundary. Callers never supply storage names, song ids, collection
names, or a delete order, and no facade/caller opens a transaction around this
primitive (AR-SDR-4).

Atomicity mirrors ``MlInferenceRepo.replace_song_inference_results`` exactly: every
statement runs inside one repository-owned ``begin_nested`` savepoint and the unit
commits exactly once on success. On any failure the savepoint is rolled back (no
uncommitted partial write can leak) and the exception propagates, so a failed
reset exposes no partial-success result and leaves the session usable.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from sqlalchemy import Table, delete, text

from nomarr.helpers.constants.db_batches import LIBRARY_CLEAR_LOCK_TIMEOUT_MS
from nomarr.persistence.database.app_repo import CALIBRATION_META_KEYS
from nomarr.persistence.models.calibration_history import CalibrationHistory
from nomarr.persistence.models.calibration_state import CalibrationState
from nomarr.persistence.models.embedding import Embedding
from nomarr.persistence.models.library_folder import LibraryFolder
from nomarr.persistence.models.library_map import LibraryMapLayout, LibraryMapPoint
from nomarr.persistence.models.library_scan import LibraryScan
from nomarr.persistence.models.lidarr_request import LidarrRequest
from nomarr.persistence.models.meta import Meta
from nomarr.persistence.models.ml_embedding_stream import MlEmbeddingStream
from nomarr.persistence.models.ml_output_stream import MlOutputStream
from nomarr.persistence.models.pipeline_state import PipelineState
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_duplicate_dismissal import SongDuplicateDismissal
from nomarr.persistence.models.song_mood_calibration_marker import SongMoodCalibrationMarker
from nomarr.persistence.models.song_state_assignment import SongStateAssignment
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions

if TYPE_CHECKING:
    from sqlalchemy.orm import Session, scoped_session

# Physical table representations owned by the reset. Enumerating them here (not
# in any caller) is what lets persistence own storage mechanics end-to-end.
_T_EMBEDDINGS = cast("Table", Embedding.__table__)
_T_OUTPUT_STREAMS = cast("Table", MlOutputStream.__table__)
_T_EMBEDDING_STREAMS = cast("Table", MlEmbeddingStream.__table__)
_T_MOOD_MARKERS = cast("Table", SongMoodCalibrationMarker.__table__)
_T_SONG_STATE_ASSIGNMENTS = cast("Table", SongStateAssignment.__table__)
_T_SONG_TAGS = cast("Table", SongTag.__table__)
_T_SONGS = cast("Table", Song.__table__)
_T_PIPELINE_STATES = cast("Table", PipelineState.__table__)
_T_LIBRARY_SCANS = cast("Table", LibraryScan.__table__)
_T_LIBRARY_FOLDERS = cast("Table", LibraryFolder.__table__)
_T_TAGS = cast("Table", Tag.__table__)
_T_CALIBRATION_STATES = cast("Table", CalibrationState.__table__)
_T_CALIBRATION_HISTORY = cast("Table", CalibrationHistory.__table__)
_T_MAP_POINTS = cast("Table", LibraryMapPoint.__table__)
_T_MAP_LAYOUTS = cast("Table", LibraryMapLayout.__table__)
_T_DUPLICATE_DISMISSALS = cast("Table", SongDuplicateDismissal.__table__)
_T_LIDARR_REQUESTS = cast("Table", LidarrRequest.__table__)
_T_META = cast("Table", Meta.__table__)

# Everything the reset clears, children before parents.
_RESET_TABLES = (
    _T_EMBEDDINGS,
    _T_OUTPUT_STREAMS,
    _T_EMBEDDING_STREAMS,
    _T_MOOD_MARKERS,
    _T_SONG_STATE_ASSIGNMENTS,
    _T_SONG_TAGS,
    _T_MAP_POINTS,
    _T_MAP_LAYOUTS,
    _T_DUPLICATE_DISMISSALS,
    _T_LIDARR_REQUESTS,
    _T_SONGS,
    _T_PIPELINE_STATES,
    _T_LIBRARY_SCANS,
    _T_LIBRARY_FOLDERS,
    _T_TAGS,
    _T_CALIBRATION_HISTORY,
    _T_CALIBRATION_STATES,
)


class LibraryResetRepo:
    """Repository owning the all-or-nothing global library reset aggregate."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    def reset_library_data(self) -> None:
        """Atomically clear the documented reset data set.

        Truncates every reset table in one statement and deletes the
        calibration meta keys, inside one repository-owned ``begin_nested``
        savepoint, and commits once
        on success. On any failure the savepoint rolls back and the exception
        propagates, so no partial-success result is ever exposed. The method
        takes no caller-provided collections, song ids, library ids, or storage
        identifiers and returns ``None``.

        Tables whose parent (``libraries``) is preserved (``pipeline_states``,
        ``library_scans``, ``library_folders``) are listed explicitly, and so are
        the calibration tables and calibration meta keys. If the table locks are
        not free within ``LIBRARY_CLEAR_LOCK_TIMEOUT_MS`` the clear fails and
        nothing changes. ``song_states``,
        ``libraries``, and every preserved-boundary table are never touched.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                # A table-wide DELETE rewrites every row (a library clear ran 41 s, near
                # the 30 s statement timeout); TRUNCATE drops the rows in about 20 ms and
                # is transactional. Every table that references one of these is in the
                # list, so no CASCADE is needed and a new referencing table fails loudly.
                # The lock timeout stops the clear queueing every other query behind it.
                self._session.execute(text(f"SET LOCAL lock_timeout = {LIBRARY_CLEAR_LOCK_TIMEOUT_MS}"))
                names = ", ".join(self._quoted(table) for table in _RESET_TABLES)
                self._session.execute(text(f"TRUNCATE {names}"))
                self._session.execute(delete(_T_META).where(_T_META.c.key.in_(CALIBRATION_META_KEYS)))
            self._session.commit()

    def _quoted(self, table: Table) -> str:
        bind = self._session.get_bind()
        return bind.dialect.identifier_preparer.format_table(table)
