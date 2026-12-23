"""Application composition root and dependency injection container.

This module defines the Application class, which serves as the strict DI container
and lifecycle manager for the Nomarr application. All services, workers, and infrastructure
are owned and initialized by the Application instance.

Architecture:
- Application owns: config, db, services, workers, health monitor
- All configuration values are instance attributes (no module-level config globals)
- Services are registered via register_service() during start()
- Access services via: application.get_service("name") or application.services["name"]
- Do NOT construct services directly outside of this class

The singleton instance is available as `application` at module level.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from nomarr.__version__ import __version__
from nomarr.facades.analytics import AnalyticsFacade
from nomarr.facades.calibration import CalibrationFacade
from nomarr.facades.keys import KeyFacade
from nomarr.facades.library import LibraryFacade, LibraryFacadeConfig
from nomarr.facades.navidrome import NavidromeFacade
from nomarr.facades.playlist_import import PlaylistImportFacade
from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
from nomarr.helpers.constants.worker_limits import JOBS_STOP_TIMEOUT_S
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.db import Database
from nomarr.services.config_svc import ConfigService
from nomarr.services.health_monitor_svc import HealthMonitorService
from nomarr.services.pipeline_svc import LibraryPipelineService
from nomarr.services.worker_system_svc import WorkerSystemService

logger = logging.getLogger(__name__)


def validate_environment() -> None:
    """Validate required environment variables at startup.

    Prevents workers from each spamming "missing PG_DATABASE_URL" errors.
    Fails fast with clear message if config is incomplete.

    Note: PG_DATABASE_URL must be a full PostgreSQL connection string
    (e.g., ``postgresql+psycopg2://user:pass@host:5432/db``).
    """
    required_vars = ["PG_DATABASE_URL"]
    missing = [var for var in required_vars if not os.getenv(var)]
    if missing:
        logger.critical("Missing required environment variables: %s", missing)
        sys.exit(1)


class Application:
    """Application composition root and dependency injection container.

    This class is the single source of truth for all application dependencies:
    - Configuration values (extracted from ConfigService)
    - Database instance
    - All services (keys, worker, library, processing, recalibration, etc.)
    - Workers and infrastructure (worker_system, health_monitor)
    - Lifecycle management (start/stop)

    Architecture:
    - Application owns all dependencies as instance attributes
    - All config-derived values are computed in __init__
    - Services are registered via register_service() during start()
    - Access services via: application.get_service("name") or application.services["name"]
    - Do NOT construct services directly outside of this class

    Configuration Access:
    - Raw config is PRIVATE (_config_service) and used only internally in Application
    - External modules MUST NOT access application._config_service directly
    - To access config outside app.py, use: application.get_service("config").get_config()
    - Prefer using specific instance attributes (api_host, models_dir, etc.) over raw config

    The singleton instance is available as `application` at module level.
    """

    def __init__(self) -> None:
        """Initialize application with core dependencies.

        Loads configuration, validates environment, provisions database, and creates the Database instance.
        Services are initialized later during start().
        """
        validate_environment()
        self._ensure_database_provisioned()
        # Migrate before ConfigService bootstraps, so a fresh database has the
        # config table when settings are first seeded into it.
        from nomarr.workflows.platform.prepare_database_wf import prepare_database_workflow, run_database_migrations

        run_database_migrations()
        config_service = ConfigService()
        from nomarr.services.config_svc import (
            INTERNAL_HOST,
            INTERNAL_NAMESPACE,
            INTERNAL_POLL_INTERVAL,
            INTERNAL_PORT,
            INTERNAL_VERSION_TAG,
            INTERNAL_WORKER_ENABLED,
        )

        # Static snapshots — infrastructure values that cannot change at runtime
        self.library_root: str | None = config_service.get("library_root")
        self.models_dir: str = str(config_service.get("models_dir", "/app/models"))
        self.admin_password_config: str | None = config_service.get("admin_password")
        self.api_host: str = INTERNAL_HOST
        self.api_port: int = INTERNAL_PORT
        self.worker_enabled_default: bool = INTERNAL_WORKER_ENABLED
        self.worker_poll_interval: int = INTERNAL_POLL_INTERVAL
        self.namespace: str = INTERNAL_NAMESPACE
        self.version_tag_key: str = INTERNAL_VERSION_TAG
        from nomarr.components.ml.onnx.ml_discovery_comp import compute_model_suite_hash

        self.tagger_version: str = compute_model_suite_hash(self.models_dir)
        logger.debug(f"[Application] Model suite hash (tagger_version): {self.tagger_version}")
        self.db = Database(url=os.environ["PG_DATABASE_URL"])
        prepare_database_workflow(self.db, models_dir=self.models_dir)
        self._config_service = config_service
        self.services: dict[str, Any] = {}
        self.worker_system: WorkerSystemService | None = None
        self.health_monitor: HealthMonitorService | None = None
        self._heartbeat_thread: threading.Thread | None = None
        self._running = False
        self._starting = False  # start() has begun: stop() must tear down what it already started

    def register_service(self, name: str, service: Any) -> None:
        """Register a service in the DI container.

        Args:
            name: Service name for lookup
            service: Service instance

        """
        self.services[name] = service

    def get_service(self, name: str) -> Any:
        """Get a service from the DI container.

        Args:
            name: Service name

        Returns:
            Service instance

        Raises:
            KeyError: If service not found

        """
        if name not in self.services:
            msg = f"Service '{name}' not found. Available services: {list(self.services.keys())}"
            raise KeyError(msg)
        return self.services[name]

    def _ensure_database_provisioned(self) -> None:
        """Ensure PostgreSQL is reachable before creating the Database connection.

        PostgreSQL databases are pre-provisioned (no first-run user/database
        creation needed). This method only waits for the server to accept
        connections.

        Raises:
            RuntimeError: If PostgreSQL is unreachable after 60 seconds.

        """
        pg_url = os.environ["PG_DATABASE_URL"]
        max_attempts = 30
        for attempt in range(1, max_attempts + 1):
            try:
                from sqlalchemy import text

                from nomarr.persistence.pg_engine import create_pg_engine

                engine = create_pg_engine(pg_url)
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))
                engine.dispose()
                logger.info("PostgreSQL reachable (attempt %d/%d)", attempt, max_attempts)
                return
            except Exception as exc:
                if attempt == max_attempts:
                    msg = f"Cannot connect to PostgreSQL after {max_attempts} attempts: {exc}"
                    raise RuntimeError(msg) from exc
                logger.debug(
                    "PostgreSQL not ready yet (attempt %d/%d): %s",
                    attempt,
                    max_attempts,
                    exc,
                )
                time.sleep(2)

    def _start_app_heartbeat(self) -> None:
        """Start background heartbeat thread."""
        db = self.db

        def heartbeat_loop() -> None:
            while self._running:
                try:
                    db.app.update_health("app", status="healthy", last_seen=now_ms().value)
                except Exception as e:
                    logger.exception(f"[Application] Heartbeat error: {e}")
                time.sleep(5)

        self._heartbeat_thread = threading.Thread(target=heartbeat_loop, daemon=True, name="AppHeartbeat")
        self._heartbeat_thread.start()
        logger.debug("[Application] App heartbeat started")

    def start(self) -> None:
        """Start the application - initialize all services, workers, and background tasks.

        This method:
        1. Cleans ephemeral runtime state (health table truncation) from previous sessions
        2. Initializes authentication (API keys, passwords, sessions)
        3. Registers all services in self.services (DI container)
        4. Starts workers, health monitor, and info service (GPU monitor)

        All dependencies are injected via constructors using instance attributes.
        Services are registered via register_service() for access by interfaces.
        """
        if self._running:
            logger.warning("[Application] Already running, ignoring start() call")
            return
        self._starting = True
        logger.debug("[Application] Starting...")
        logger.debug("[Application] Cleaning ephemeral runtime state...")
        self.db.app.truncate_health()
        self.db.app.update_health(
            "app",
            status="starting",
            last_seen=now_ms().value,
        )
        logger.debug("[Application] Initializing authentication...")
        cf_access_file = os.environ.get("NOMARR_NAVIDROME_CF_ACCESS_FILE")
        key_service = KeyFacade(self.db, cf_access_file=Path(cf_access_file) if cf_access_file else None)
        key_service.get_or_create_admin_password(self.admin_password_config)
        key_service.load_sessions_from_db()
        self.register_service("keys", key_service)
        self.register_service("config", self._config_service)
        logger.debug("[Application] Initializing services...")
        from nomarr.facades.ml import MLConfig, MLFacade

        ml_cfg = MLConfig(models_dir=str(self.models_dir))
        ml_service = MLFacade(db=self.db, cfg=ml_cfg)
        self.register_service("ml", ml_service)
        from nomarr.services.health_monitor_svc import HealthMonitorConfig

        health_cfg = HealthMonitorConfig()
        self.health_monitor = HealthMonitorService(cfg=health_cfg, db=self.db)
        self.health_monitor.start()
        self.register_service("health_monitor", self.health_monitor)
        logger.debug("[Application] HealthMonitorService started")
        from nomarr.services.background_tasks_svc import BackgroundTaskService

        background_tasks = BackgroundTaskService()
        self.register_service("background_tasks", background_tasks)
        logger.debug("[Application] Initializing AnalyticsFacade...")
        from nomarr.facades.analytics import AnalyticsConfig

        analytics_cfg = AnalyticsConfig(namespace=self.namespace)
        analytics_service = AnalyticsFacade(db=self.db, cfg=analytics_cfg)
        self.register_service("analytics", analytics_service)
        logger.debug("[Application] Initializing NavidromeFacade...")
        from nomarr.facades.navidrome import NavidromeConfig

        navidrome_cfg = NavidromeConfig(
            namespace=self.namespace,
        )
        navidrome_service = NavidromeFacade(db=self.db, cfg=navidrome_cfg, config_service=self._config_service)
        self.register_service("navidrome", navidrome_service)
        from nomarr.services.pipeline_svc import PipelineConfig

        pipeline_svc = LibraryPipelineService(
            db=self.db,
            bts=background_tasks,
            cfg=PipelineConfig(
                models_dir=str(self.models_dir),
                namespace=self.namespace,
                version_tag_key=self.version_tag_key,
                tagger_version=self.tagger_version,
            ),
            config_service=self._config_service,
            on_tags_written=navidrome_service.trigger_rescan,
        )
        self.register_service("pipeline", pipeline_svc)
        from nomarr.facades.calibration import CalibrationConfig

        calibration_cfg = CalibrationConfig(models_dir=str(self.models_dir), namespace=self.namespace)
        calibration_service = CalibrationFacade(db=self.db, cfg=calibration_cfg, pipeline=pipeline_svc)
        self.register_service("calibration", calibration_service)
        logger.debug("[Application] Initializing PlaylistImportFacade...")
        playlist_import_service = PlaylistImportFacade(db=self.db, config_service=self._config_service)
        self.register_service("playlist_import", playlist_import_service)
        if self.library_root:
            logger.debug(f"[Application] Registering LibraryFacade with namespace={self.namespace}")
            library_cfg = LibraryFacadeConfig(
                models_dir=str(self.models_dir),
                namespace=self.namespace,
                tagger_version=self.tagger_version,
                library_root=self.library_root,
                playback_cache_dir=str(
                    Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache" / "playback"
                ),
            )
            from nomarr.services.file_watcher_svc import FileWatcherService

            file_watcher = FileWatcherService(db=self.db, pipeline=pipeline_svc, debounce_seconds=2.0)
            self.register_service("file_watcher", file_watcher)
            library_service = LibraryFacade(
                cfg=library_cfg, db=self.db, pipeline=pipeline_svc, file_watcher_service=file_watcher
            )
            self.register_service("library", library_service)

            # Tag extraction worker: reads audio tags for files discovered in Pass 1
            from nomarr.services.workers.tag_extraction_worker import TagExtractionWorker

            tag_worker = TagExtractionWorker(db=self.db)
            self.register_service("tag_worker", tag_worker)
            library_service.data_services.tag_worker = tag_worker
            tag_worker.start()
            logger.debug("[Application] Tag extraction worker started")

            # Sync watchers in background - observer.start() traverses the entire
            # directory tree to register inotify watches, which blocks for large libraries.
            # Nothing downstream depends on watchers being active at startup.
            def _sync_watchers_bg() -> None:
                try:
                    file_watcher.sync_watchers()
                    logger.debug("[Application] File watchers synced with library collection")
                except Exception:
                    logger.exception("[Application] Failed to sync file watchers")

            threading.Thread(target=_sync_watchers_bg, name="file-watcher-sync", daemon=True).start()
        else:
            logger.debug("[Application] No library root configured, library service not started")
        from nomarr.facades.metadata import MetadataFacade

        metadata_service = MetadataFacade(db=self.db)
        self.register_service("metadata", metadata_service)
        tagging_service = TaggingFacade(
            database=self.db,
            cfg=TaggingFacadeConfig(
                models_dir=self.models_dir,
                namespace=self.namespace,
                version_tag_key=self.version_tag_key,
            ),
            pipeline=pipeline_svc,
            config_service=self._config_service,
        )
        self.register_service("tagging", tagging_service)
        from nomarr.facades.preferences import PreferencesFacade

        self.register_service("preferences", PreferencesFacade(self.db))
        cleared = pipeline_svc.clear_work_dirs()
        logger.debug("[Application] Cleared %d files from library work folders on startup", cleared)
        recovery_counts = pipeline_svc.recover_stale_states()
        logger.debug("[Application] Recovered pipeline stale states on startup: %s", recovery_counts)
        recovered_scans = pipeline_svc.recover_stale_heartbeats()
        logger.debug("[Application] Recovered stale library scans on startup: %d", recovered_scans)
        # Vector services (search and maintenance)
        from nomarr.facades.vector_maintenance import VectorMaintenanceFacade
        from nomarr.facades.vector_search import VectorSearchFacade

        vector_search_service = VectorSearchFacade(db=self.db, config_svc=self._config_service)
        self.register_service("vector_search", vector_search_service)

        # Research: blind playlist comparison over a cached section index
        from nomarr.facades.research_compare import CompareFacade
        from nomarr.services.section_index_svc import SectionIndexService

        section_cache = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache"
        section_index_service = SectionIndexService(
            db=self.db, bts=background_tasks, cache_dir=section_cache, models_dir=str(self.models_dir)
        )
        self.register_service("section_index", section_index_service)
        section_index_service.preload()
        self.register_service("research_compare", CompareFacade(db=self.db, sections=section_index_service))
        from nomarr.facades.research_duels import DuelFacade

        self.register_service("research_duels", DuelFacade(db=self.db, sections=section_index_service))
        from nomarr.facades.research_moods import MoodDuelFacade

        self.register_service("research_moods", MoodDuelFacade(db=self.db, sections=section_index_service))
        from nomarr.facades.genre_sound import GenreSoundFacade
        from nomarr.services.sound_neighbour_svc import SoundNeighbourService

        sound_neighbours = SoundNeighbourService(
            db=self.db,
            bts=background_tasks,
            cache_dir=section_cache,
            backbone=lambda: str(self._config_service.get("pp_backbone_id", "effnet")),
        )
        self.register_service("sound_neighbours", sound_neighbours)
        genre_sound = GenreSoundFacade(db=self.db, neighbours=sound_neighbours, config_service=self._config_service)
        self.register_service("genre_sound", genre_sound)
        genre_sound.preload()
        sound_neighbours.start_maintenance()
        from nomarr.facades.library_map import LibraryMapFacade
        from nomarr.services.library_map_svc import LibraryMapService

        library_map = LibraryMapService(
            db=self.db,
            bts=background_tasks,
            backbone=lambda: str(self._config_service.get("pp_backbone_id", "effnet")),
        )
        self.register_service("library_map_builder", library_map)
        self.register_service(
            "library_map", LibraryMapFacade(db=self.db, maps=library_map, config_service=self._config_service)
        )
        library_map.start_maintenance()
        from nomarr.facades.seasonal import SeasonalFacade

        self.register_service("seasonal", SeasonalFacade(db=self.db, config_service=self._config_service))
        from nomarr.facades.text_search import TextSearchFacade
        from nomarr.services.text_search_svc import TextSearchService

        text_search_service = TextSearchService(
            db=self.db,
            bts=background_tasks,
            models_dir=lambda: str(self.models_dir),
            # The worker system is made further down: until then (and when workers are off) nothing is analysing.
            is_analysis_active=lambda: self.worker_system is not None and self.worker_system.is_analysis_active(),
        )
        self.register_service("text_search_service", text_search_service)
        self.register_service("text_search", TextSearchFacade(db=self.db, service=text_search_service))
        text_search_service.start_maintenance()
        from nomarr.facades.format_conversion import FormatConversionFacade

        self.register_service(
            "format_conversion",
            FormatConversionFacade(db=self.db, pipeline=pipeline_svc, config_service=self._config_service),
        )
        from nomarr.facades.lidarr import LidarrFacade
        from nomarr.services.lidarr_svc import LidarrService

        lidarr_service = LidarrService(db=self.db, config_service=self._config_service)
        lidarr_service.start()
        self.register_service("lidarr_runtime", lidarr_service)
        self.register_service("lidarr", LidarrFacade(db=self.db, service=lidarr_service))

        from nomarr.facades.duplicates import DuplicatesFacade

        self.register_service(
            "duplicates", DuplicatesFacade(db=self.db, neighbours=sound_neighbours, pipeline=pipeline_svc)
        )
        from nomarr.facades.mood_mix import MoodMixFacade

        self.register_service(
            "mood_mix", MoodMixFacade(db=self.db, sections=section_index_service, config_service=self._config_service)
        )

        from nomarr.facades.song_mix import SongMixFacade

        self.register_service("song_mix", SongMixFacade(db=self.db, config_service=self._config_service))

        vector_maintenance_service = VectorMaintenanceFacade(
            db=self.db,
            models_dir=self.models_dir,
            config_svc=self._config_service,
        )
        self.register_service("vector_maintenance", vector_maintenance_service)
        logger.debug("[Application] Initializing discovery-based worker system...")
        processor_config = self._config_service.make_processor_config()
        worker_count = self._config_service.get_worker_count("tagger")
        self.worker_system = WorkerSystemService(
            db=self.db,
            processor_config=processor_config,
            pipeline_svc=pipeline_svc,
            health_monitor=self.health_monitor,
            worker_count=worker_count,
            default_enabled=self.worker_enabled_default,
        )
        self.register_service("worker_system", self.worker_system)
        library_facade = self.services.get("library")
        if library_facade is not None:
            # A library clear or removal stops these first and clears what they built from the old songs.
            library_facade.data_services.ml_workers = self.worker_system
            library_facade.data_services.section_index = section_index_service
            library_facade.data_services.sound_neighbours = sound_neighbours
            library_facade.data_services.library_map = library_map
            library_facade.data_services.text_search = text_search_service
        if self.worker_system.is_worker_system_enabled():
            self.worker_system.start_all_workers()
        else:
            logger.debug("[Application] Worker system disabled, not starting workers")
        pipeline_svc.resume_owed_calibration()
        self._config_service.subscribe("tagger_worker_count", self._on_tagger_worker_count_changed)
        logger.debug("[Application] Subscribed to tagger_worker_count changes")
        logger.debug("[Application] Initializing InfoService...")
        from nomarr.services.info_svc import InfoConfig, InfoService

        info_cfg = InfoConfig(
            version=__version__,
            namespace=self.namespace,
            models_dir=str(self.models_dir),
            db=self.db,
            health_monitor=self.health_monitor,
            api_host=self.api_host,
            api_port=self.api_port,
            worker_enabled_default=self.worker_enabled_default,
            tagger_worker_count=self._config_service.get_worker_count("tagger"),
            poll_interval=float(self.worker_poll_interval),
        )
        info_service = InfoService(cfg=info_cfg, workers_coordinator=self.worker_system)
        self.register_service("info", info_service)
        logger.debug("[Application] Starting InfoService (GPU monitor)...")
        info_service.start()
        self._running = True
        self._start_app_heartbeat()
        self.db.app.update_health(
            "app",
            status="healthy",
            last_seen=now_ms().value,
        )

        # Summary log with key startup info
        from nomarr.facades import keys as keys_svc

        sessions = len(keys_svc._session_cache) if "keys" in self.services else 0
        worker_count = (
            self.worker_system.get_worker_count() if self.worker_system and self.worker_system._started else 0
        )
        logger.info(
            "[Application] Ready | %d session(s) | %d worker(s) | GPU monitor: %s",
            sessions,
            worker_count,
            "enabled" if "info" in self.services else "disabled",
        )
        logger.debug("[Application] Started successfully")

    def _on_tagger_worker_count_changed(self, _config_key: str, _config_value: Any) -> None:
        """Handle live changes to tagger_worker_count config.

        Computes the delta between desired and current worker count, then
        delegates to WorkerSystemService to add or remove workers.

        Args:
            key: The config key that changed (always "tagger_worker_count").
            value: The new config value.

        """
        if self.worker_system is None:
            logger.debug("[Application] _on_tagger_worker_count_changed: no worker_system, ignoring")
            return
        new_count = self._config_service.get_worker_count("tagger")
        asked_for = self.worker_system.worker_count
        self.worker_system.worker_count = new_count  # later starts and the status use the new setting
        current_count = self.worker_system.get_worker_count()
        # A pool that is short (dead workers, a refused tier) must not turn a lower setting into added
        # workers, so only a raised setting adds and only a lowered one removes.
        delta = max(new_count - current_count, 0) if new_count > asked_for else min(new_count - current_count, 0)
        if delta > 0:
            logger.info(
                "[Application] tagger_worker_count changed: %d → %d, adding %d worker(s)",
                current_count,
                new_count,
                delta,
            )
            self.worker_system.add_workers(delta)
        elif delta < 0:
            logger.info(
                "[Application] tagger_worker_count changed: %d → %d, removing %d worker(s)",
                current_count,
                new_count,
                abs(delta),
            )
            self.worker_system.remove_workers(abs(delta))
        else:
            logger.debug("[Application] tagger_worker_count unchanged at %d", new_count)

    def stop(self) -> None:
        """Stop the application - clean shutdown of all services and workers."""
        if not (self._running or self._starting):
            return
        logger.info("[Application] Shutting down...")
        if "file_watcher" in self.services:
            logger.info("[Application] Stopping file watchers...")
            file_watcher = self.services["file_watcher"]
            file_watcher.stop_all()
            logger.info("[Application] File watchers stopped")
        if "pipeline" in self.services:
            # Format conversions, tag writes and calibration run in non-daemon threads: without this the
            # process waits for them until Docker kills it, and a restart cuts them off mid-file.
            try:
                self.services["pipeline"].stop_all_jobs(JOBS_STOP_TIMEOUT_S)
            except Exception:
                logger.warning("[Application] Background jobs did not all stop", exc_info=True)
        if "tag_worker" in self.services:
            logger.info("[Application] Stopping tag extraction worker...")
            self.services["tag_worker"].stop()
            self.services["tag_worker"].join(timeout=5)
            logger.info("[Application] Tag extraction worker stopped")
        if "text_search_service" in self.services:
            # Told first without waiting, so the vibe backfill process ends while the workers are stopped: waiting
            # for it here, ahead of them, could use up docker's stop timeout.
            self.services["text_search_service"].signal_stop()
        if self.worker_system:
            logger.info("[Application] Stopping worker processes...")
            self.worker_system.stop_all_workers()
            logger.info("[Application] Worker processes stopped")
        if "text_search_service" in self.services:
            # Waits (bounded) for the backfill process and its GPU memory promise; the database is still usable.
            self.services["text_search_service"].stop()
        if "lidarr_runtime" in self.services:
            self.services["lidarr_runtime"].stop()
        if "sound_neighbours" in self.services:
            self.services["sound_neighbours"].stop()
        if "library_map_builder" in self.services:
            self.services["library_map_builder"].stop()
        if "section_index" in self.services:
            self.services["section_index"].stop()
        if "info" in self.services:
            logger.info("[Application] Stopping InfoService (GPU monitor)...")
            self.services["info"].stop()
            logger.info("[Application] InfoService stopped")
        if hasattr(self, "health_monitor") and self.health_monitor:
            logger.info("[Application] Stopping health monitor...")
            self.health_monitor.stop()
        try:
            self.db.app.update_health(
                "app",
                status="stopping",
                last_seen=now_ms().value,
            )
            logger.info("[Application] Cleaning ephemeral runtime state...")
            self.db.app.truncate_health()
        except Exception as e:
            logger.warning(f"[Application] DB unavailable during shutdown (expected if containers stopping): {e}")
        self._running = False
        self._starting = False
        logger.info("[Application] Shutdown complete - all workers stopped")

    def is_running(self) -> bool:
        """Check if application is running."""
        return self._running


# Module-level singleton, initialized at import time (except during tests)
# Type is Application at runtime, None only during pytest
application: Application
if os.environ.get("PYTEST_CURRENT_TEST") is None:
    application = Application()
else:
    application = None  # type: ignore[assignment]  # Tests don't use the singleton
