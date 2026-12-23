"""Database connection and session management for PostgreSQL.

Provides the :class:`Database` facade that creates a SQLAlchemy engine,
scoped session, and all repository instances, and exposes the ``app``,
``library``, and ``ml`` sub-facades.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy.orm import scoped_session

from nomarr.persistence.database.app_repo import AppRepository
from nomarr.persistence.database.calibration_repo import CalibrationRepo
from nomarr.persistence.database.duplicate_repo import DuplicateRepository
from nomarr.persistence.database.embedding_stream_repo import EmbeddingStreamRepository
from nomarr.persistence.database.folder_repo import FolderRepository
from nomarr.persistence.database.library_map_repo import LibraryMapRepo
from nomarr.persistence.database.library_repo import LibraryRepository
from nomarr.persistence.database.library_reset_repo import LibraryResetRepo
from nomarr.persistence.database.lidarr_repo import LidarrRepository
from nomarr.persistence.database.ml_inference_repo import MlInferenceRepo
from nomarr.persistence.database.model_repo import ModelRepo
from nomarr.persistence.database.output_repo import OutputRepo
from nomarr.persistence.database.pipeline_repo import PipelineRepository
from nomarr.persistence.database.scan_repo import ScanRepository
from nomarr.persistence.database.seasonal_repo import SeasonalRepository
from nomarr.persistence.database.song_hydration_repo import SongHydrationRepository
from nomarr.persistence.database.song_repo import SongRepository
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.database.song_tag_repo import SongTagRepository
from nomarr.persistence.database.tag_repo import TagRepository
from nomarr.persistence.database.vector_repo import VectorRepo
from nomarr.persistence.pg_engine import create_pg_engine, session_factory
from nomarr.persistence.sql.song_id_pin import pinned_song_ids

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

logger = logging.getLogger(__name__)


class Database:
    """PostgreSQL database facade.

    Creates a SQLAlchemy engine and scoped session, instantiates all
    repository classes, and exposes the ``app``, ``library``, and ``ml``
    sub-facades for application, library, and ML operations.
    """

    def __init__(
        self,
        *,
        url: str,
        echo: bool = False,
        pool_size: int = 5,
        max_overflow: int = 10,
    ) -> None:
        """Initialize PostgreSQL connection and all repositories.

        Args:
            url: PostgreSQL connection URL (e.g., ``postgresql+psycopg2://...``).
            echo: If ``True``, log all SQL statements.
            pool_size: Connection pool size.
            max_overflow: Max overflow connections beyond pool_size.

        """
        self._url = url

        # Create engine and scoped session
        self._pg_engine = create_pg_engine(
            url,
            echo=echo,
            pool_size=pool_size,
            max_overflow=max_overflow,
        )
        _factory = session_factory(self._pg_engine)
        self._scoped = scoped_session(_factory)

        # Instantiate all repositories
        self._scan_repo = ScanRepository(self._scoped)
        self._library_repo = LibraryRepository(self._scoped)
        self._song_state_repo = SongStateRepository(self._scoped)
        self._pipeline_repo = PipelineRepository(self._scoped)
        self._song_repo = SongRepository(self._scoped)
        self._app_repo = AppRepository(
            self._scoped,
            song_repo=self._song_repo,
            library_repo=self._library_repo,
            song_state_repo=self._song_state_repo,
        )
        self._folder_repo = FolderRepository(self._scoped)
        self._tag_repo = TagRepository(self._scoped)
        # The song-tag repository is
        # the Tier-2 owner of the private locator-addressed mood intent, so it
        # receives the tag/song/library resolvers it composes privately.
        self._song_tag_repo = SongTagRepository(
            self._scoped,
            tag_repo=self._tag_repo,
            song_repo=self._song_repo,
            library_repo=self._library_repo,
        )
        self._song_hydration_repo = SongHydrationRepository(
            session=self._scoped,
            song_repo=self._song_repo,
            tag_repo=self._tag_repo,
            song_tag_repo=self._song_tag_repo,
            song_state_repo=self._song_state_repo,
            library_repo=self._library_repo,
            pipeline_repo=self._pipeline_repo,
        )
        self._vector_repo = VectorRepo(self._scoped)
        self._library_map_repo = LibraryMapRepo(self._scoped)
        self._model_repo = ModelRepo(self._scoped)
        self._output_repo = OutputRepo(
            self._scoped,
            library_repo=self._library_repo,
            song_repo=self._song_repo,
        )
        self._calibration_repo = CalibrationRepo(self._scoped)
        self._embedding_stream_repo = EmbeddingStreamRepository(
            self._scoped,
            library_repo=self._library_repo,
            song_repo=self._song_repo,
        )
        self._ml_inference_repo = MlInferenceRepo(self._scoped)
        self._lidarr_repo = LidarrRepository(self._scoped)
        self._library_reset_repo = LibraryResetRepo(self._scoped)

        # Import here to avoid circular imports
        from nomarr.persistence.api.application import AppDb
        from nomarr.persistence.api.library import LibraryDb
        from nomarr.persistence.api.library_duplicates import LibraryDuplicatesDb
        from nomarr.persistence.api.library_regions import LibraryRegionsDb
        from nomarr.persistence.api.library_scans import LibraryScansDb
        from nomarr.persistence.api.library_songs import LibrarySongsDb
        from nomarr.persistence.api.library_tags import LibraryTagsDb
        from nomarr.persistence.api.lidarr import LidarrDb
        from nomarr.persistence.api.ml import MlDb
        from nomarr.persistence.api.seasonal import SeasonalDb

        # Create sub-facades
        self.app = AppDb(
            session=self._scoped,
            app_repo=self._app_repo,
            song_state_repo=self._song_state_repo,
            pipeline_repo=self._pipeline_repo,
        )
        songs = LibrarySongsDb(
            session=self._scoped,
            song_repo=self._song_repo,
            folder_repo=self._folder_repo,
            song_state_repo=self._song_state_repo,
            song_hydration_repo=self._song_hydration_repo,
            # LibrarySongsDb resolves the Library natural key to the private
            # storage library_id for folder and library-scoped song intents.
            library_repo=self._library_repo,
            app_repo=self._app_repo,
        )
        tags = LibraryTagsDb(
            session=self._scoped,
            tag_repo=self._tag_repo,
            song_tag_repo=self._song_tag_repo,
            # LibraryTagsDb resolves SongIdentity to the private storage song_id
            # internally, using the library natural key first.
            song_repo=self._song_repo,
            library_repo=self._library_repo,
            song_state_repo=self._song_state_repo,
        )
        # LibraryScansDb resolves the Library natural key to the private storage
        # library_id internally.
        scans = LibraryScansDb(
            session=self._scoped,
            scan_repo=self._scan_repo,
            library_repo=self._library_repo,
        )
        regions = LibraryRegionsDb(
            session=self._scoped,
            library_repo=self._library_repo,
            song_state_repo=self._song_state_repo,
            pipeline_repo=self._pipeline_repo,
        )
        self.library = LibraryDb(
            session=self._scoped,
            songs=songs,
            tags=tags,
            scans=scans,
            regions=regions,
            library_reset_repo=self._library_reset_repo,
            duplicates=LibraryDuplicatesDb(
                duplicate_repo=DuplicateRepository(self._scoped), library_repo=self._library_repo
            ),
        )
        self.lidarr = LidarrDb(self._lidarr_repo)
        self.seasonal = SeasonalDb(seasonal_repo=SeasonalRepository(self._scoped), library_repo=self._library_repo)
        self.ml = MlDb(
            session=self._scoped,
            vector_repo=self._vector_repo,
            model_repo=self._model_repo,
            output_repo=self._output_repo,
            calibration_repo=self._calibration_repo,
            embedding_stream_repo=self._embedding_stream_repo,
            ml_inference_repo=self._ml_inference_repo,
            library_map_repo=self._library_map_repo,
        )

    def pinned_song_ids(self) -> AbstractContextManager[None]:
        """Within the block, each song locator is resolved to its row at most once.

        For a unit of work on one song that spans several facade operations (a
        worker's write), so they stop re-resolving the same song. Per thread.
        """
        return pinned_song_ids()

    def release_thread_session(self) -> None:
        """Return the calling thread's session (and its connection) to the pool.

        For pool threads that run units of work; the engine stays open.
        """
        self._scoped.remove()

    def close(self) -> None:
        """Remove the scoped session and dispose the PostgreSQL engine."""
        self._scoped.remove()
        self._pg_engine.dispose()

    def get_version(self) -> str | None:
        """Return the current schema version."""
        return self.app.get_schema_version()
