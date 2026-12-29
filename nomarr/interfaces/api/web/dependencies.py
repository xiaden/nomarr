"""FastAPI dependency injection helpers for web endpoints."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, cast

from fastapi import HTTPException

if TYPE_CHECKING:
    from nomarr.facades.analytics import AnalyticsFacade
    from nomarr.facades.calibration import CalibrationFacade
    from nomarr.facades.duplicates import DuplicatesFacade
    from nomarr.facades.format_conversion import FormatConversionFacade
    from nomarr.facades.genre_sound import GenreSoundFacade
    from nomarr.facades.library import LibraryFacade
    from nomarr.facades.library_map import LibraryMapFacade
    from nomarr.facades.lidarr import LidarrFacade
    from nomarr.facades.metadata import MetadataFacade
    from nomarr.facades.ml import MLFacade
    from nomarr.facades.mood_mix import MoodMixFacade
    from nomarr.facades.navidrome import NavidromeFacade
    from nomarr.facades.playlist_import import PlaylistImportFacade
    from nomarr.facades.preferences import PreferencesFacade
    from nomarr.facades.research_compare import CompareFacade
    from nomarr.facades.research_duels import DuelFacade
    from nomarr.facades.research_moods import MoodDuelFacade
    from nomarr.facades.seasonal import SeasonalFacade
    from nomarr.facades.song_mix import SongMixFacade
    from nomarr.facades.tagging import TaggingFacade
    from nomarr.facades.text_search import TextSearchFacade
    from nomarr.facades.training_export import TrainingExportFacade
    from nomarr.facades.vector_maintenance import VectorMaintenanceFacade
    from nomarr.facades.vector_search import VectorSearchFacade
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.file_watcher_svc import FileWatcherService
    from nomarr.services.info_svc import InfoService
    from nomarr.services.pipeline_svc import LibraryPipelineService


def get_config() -> dict[str, Any]:
    """Get configuration dict from ConfigService."""
    from nomarr.app import application

    config_service = application.get_service("config")
    result = config_service.get_config()
    return cast("dict[str, Any]", result.config)


def get_library_service() -> LibraryFacade:
    """Get LibraryFacade instance."""
    from nomarr.app import application

    service = application.services.get("library")
    if not service:
        raise HTTPException(status_code=503, detail="Library service not available")
    service.file_watcher_service = get_file_watcher_service()
    return cast("LibraryFacade", service)


def get_analytics_service() -> AnalyticsFacade:
    """Get AnalyticsFacade instance."""
    from nomarr.app import application

    service = application.services.get("analytics")
    if not service:
        raise HTTPException(status_code=503, detail="Analytics service not available")
    return cast("AnalyticsFacade", service)


def get_calibration_service() -> CalibrationFacade:
    """Get CalibrationFacade instance."""
    from nomarr.app import application

    service = application.services.get("calibration")
    if not service:
        raise HTTPException(status_code=503, detail="Calibration service not available")
    return cast("CalibrationFacade", service)


def get_config_service() -> ConfigService:
    """Get ConfigService instance."""
    from nomarr.app import application

    service = application.services.get("config")
    if not service:
        raise HTTPException(status_code=503, detail="Config service not available")
    return cast("ConfigService", service)


def get_navidrome_service() -> NavidromeFacade:
    """Get NavidromeFacade instance."""
    from nomarr.app import application

    service = application.services.get("navidrome")
    if not service:
        raise HTTPException(status_code=503, detail="Navidrome service not available")
    return cast("NavidromeFacade", service)


def get_ml_service() -> MLFacade:
    """Get ML service instance."""
    from nomarr.app import application

    service = application.services.get("ml")
    if not service:
        raise HTTPException(status_code=503, detail="ML service not available")
    return cast("MLFacade", service)


def get_tagging_service() -> TaggingFacade:
    """Get TaggingFacade instance."""
    from nomarr.app import application

    service = application.services.get("tagging")
    if not service:
        raise HTTPException(status_code=503, detail="Tagging service not available")
    return cast("TaggingFacade", service)


def get_pipeline_service() -> LibraryPipelineService:
    """Get LibraryPipelineService instance."""
    from nomarr.app import application

    service = application.services.get("pipeline")
    if not service:
        raise HTTPException(status_code=503, detail="Pipeline service not available")
    return cast("LibraryPipelineService", service)


def get_info_service() -> InfoService:
    """Get info service instance."""
    from nomarr.app import application

    service = application.services.get("info")
    if not service:
        raise HTTPException(status_code=503, detail="Info service not available")
    return cast("InfoService", service)


def get_metadata_service() -> MetadataFacade:
    """Get MetadataFacade instance."""
    from nomarr.app import application

    service = application.services.get("metadata")
    if not service:
        raise HTTPException(status_code=503, detail="Metadata service not available")
    return cast("MetadataFacade", service)


def get_file_watcher_service() -> FileWatcherService | None:
    """Get FileWatcherService instance (optional - may not be running)."""
    from nomarr.app import application

    return cast("FileWatcherService | None", application.services.get("file_watcher"))


def get_playlist_import_service() -> PlaylistImportFacade:
    """Get PlaylistImportFacade instance."""
    from nomarr.app import application

    service = application.services.get("playlist_import")
    if not service:
        raise HTTPException(status_code=503, detail="Playlist import service not available")
    return cast("PlaylistImportFacade", service)


def get_preferences_facade() -> PreferencesFacade:
    """Get the UI preferences facade."""
    from nomarr.app import application

    return cast("PreferencesFacade", application.get_service("preferences"))


def get_compare_service() -> CompareFacade:
    """Get CompareFacade instance (blind playlist comparison)."""
    from nomarr.app import application

    service = application.services.get("research_compare")
    if not service:
        raise HTTPException(status_code=503, detail="Playlist comparison not available")
    return cast("CompareFacade", service)


def get_duel_service() -> DuelFacade:
    """Get DuelFacade instance (blind head-to-head duels)."""
    from nomarr.app import application

    service = application.services.get("research_duels")
    if not service:
        raise HTTPException(status_code=503, detail="Duels not available")
    return cast("DuelFacade", service)


def get_mood_duel_service() -> MoodDuelFacade:
    """Get MoodDuelFacade instance (blind mood duels)."""
    from nomarr.app import application

    service = application.services.get("research_moods")
    if not service:
        raise HTTPException(status_code=503, detail="Mood duels not available")
    return cast("MoodDuelFacade", service)


def get_mood_mix_service() -> MoodMixFacade:
    """Get MoodMixFacade instance (mood mixes)."""
    from nomarr.app import application

    service = application.services.get("mood_mix")
    if not service:
        raise HTTPException(status_code=503, detail="Mood mixes not available")
    return cast("MoodMixFacade", service)


def get_song_mix_service() -> SongMixFacade:
    """Get SongMixFacade instance (song path and song alchemy)."""
    from nomarr.app import application

    service = application.services.get("song_mix")
    if not service:
        raise HTTPException(status_code=503, detail="Song mixes not available")
    return cast("SongMixFacade", service)


def get_text_search_service() -> TextSearchFacade:
    """Get TextSearchFacade instance (text search)."""
    from nomarr.app import application

    service = application.services.get("text_search")
    if not service:
        raise HTTPException(status_code=503, detail="Text search not available")
    return cast("TextSearchFacade", service)


def get_vector_search_service() -> VectorSearchFacade:
    """Get VectorSearchFacade instance."""
    from nomarr.app import application

    service = application.services.get("vector_search")
    if not service:
        raise HTTPException(status_code=503, detail="Vector search service not available")
    return cast("VectorSearchFacade", service)


def get_vector_maintenance_service() -> VectorMaintenanceFacade:
    """Get VectorMaintenanceFacade instance."""
    from nomarr.app import application

    service = application.services.get("vector_maintenance")
    if not service:
        raise HTTPException(status_code=503, detail="Vector maintenance service not available")
    return cast("VectorMaintenanceFacade", service)


async def resolve_song_locator(library_service: LibraryFacade, token: str) -> SongIdentity:
    """Resolve an opaque ``nom1`` SongLocator token to a UUID-bearing locator.

    Routes call this exactly once per inbound token. A malformed/non-canonical
    token is HTTP 400 (via ``decode_song_locator_or_400``); a syntactically valid
    token whose library or song does not exist is HTTP 404. The returned
    ``SongIdentity`` is the request-scoped typed command handed to services; the
    owning boundary never re-exposes a generated integer.
    """
    from nomarr.interfaces.api.id_codec import decode_song_locator_or_400

    payload = decode_song_locator_or_400(token)
    try:
        return await asyncio.to_thread(
            library_service.build_song_locator,
            payload.library_uuid,
            payload.path,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Song not found") from exc


def get_genre_sound_service() -> GenreSoundFacade:
    """Get GenreSoundFacade instance (Curate's genre sound check)."""
    from nomarr.app import application

    service = application.services.get("genre_sound")
    if not service:
        raise HTTPException(status_code=503, detail="Genre sound check not available")
    return cast("GenreSoundFacade", service)


def get_library_map_service() -> LibraryMapFacade:
    """Get LibraryMapFacade instance (Explore's library map)."""
    from nomarr.app import application

    service = application.services.get("library_map")
    if not service:
        raise HTTPException(status_code=503, detail="Library map not available")
    return cast("LibraryMapFacade", service)


def get_seasonal_service() -> SeasonalFacade:
    """Get SeasonalFacade instance (Curate's seasonal songs)."""
    from nomarr.app import application

    service = application.services.get("seasonal")
    if not service:
        raise HTTPException(status_code=503, detail="Seasonal songs not available")
    return cast("SeasonalFacade", service)


def get_training_export_service() -> TrainingExportFacade:
    """Get TrainingExportFacade instance (the trainer's bulk export)."""
    from nomarr.app import application

    service = application.services.get("training_export")
    if not service:
        raise HTTPException(status_code=503, detail="Training export not available")
    return cast("TrainingExportFacade", service)


def get_format_conversion_service() -> FormatConversionFacade:
    """Get FormatConversionFacade instance (Curate's format conversion)."""
    from nomarr.app import application

    service = application.services.get("format_conversion")
    if not service:
        raise HTTPException(status_code=503, detail="Format conversion not available")
    return cast("FormatConversionFacade", service)


def get_lidarr_service() -> LidarrFacade:
    """Get LidarrFacade instance (the optional Lidarr connection)."""
    from nomarr.app import application

    service = application.services.get("lidarr")
    if not service:
        raise HTTPException(status_code=503, detail="Lidarr connection not available")
    return cast("LidarrFacade", service)


def get_duplicates_service() -> DuplicatesFacade:
    """Get DuplicatesFacade instance (Curate's duplicate songs)."""
    from nomarr.app import application

    service = application.services.get("duplicates")
    if not service:
        raise HTTPException(status_code=503, detail="Duplicate songs not available")
    return cast("DuplicatesFacade", service)
