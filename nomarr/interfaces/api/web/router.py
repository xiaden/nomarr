"""Combined router for all web UI endpoints.

This module aggregates all web UI routers (auth, admin, tags, etc.)
into a single router that can be included in the main FastAPI app.
"""

from fastapi import APIRouter

from nomarr.interfaces.api.web import admin_if as admin
from nomarr.interfaces.api.web import analytics_if as analytics
from nomarr.interfaces.api.web import api_key_if as api_key
from nomarr.interfaces.api.web import auth_if as auth
from nomarr.interfaces.api.web import calibration_if as calibration
from nomarr.interfaces.api.web import config_if as config
from nomarr.interfaces.api.web import duplicates_if as duplicates
from nomarr.interfaces.api.web import events_if as events
from nomarr.interfaces.api.web import format_conversion_if as format_conversion
from nomarr.interfaces.api.web import fs_if as fs
from nomarr.interfaces.api.web import genre_sound_if as genre_sound
from nomarr.interfaces.api.web import info_if as info
from nomarr.interfaces.api.web import library_if as library
from nomarr.interfaces.api.web import library_map_if as library_map
from nomarr.interfaces.api.web import library_scan_if as library_scan
from nomarr.interfaces.api.web import lidarr_if as lidarr
from nomarr.interfaces.api.web import metadata_if as metadata
from nomarr.interfaces.api.web import ml_if as ml
from nomarr.interfaces.api.web import mood_mix_if as mood_mix
from nomarr.interfaces.api.web import navidrome_if as navidrome
from nomarr.interfaces.api.web import playlist_import_if as playlist_import
from nomarr.interfaces.api.web import preferences_if as preferences
from nomarr.interfaces.api.web import research_compare_if as research_compare
from nomarr.interfaces.api.web import research_duels_if as research_duels
from nomarr.interfaces.api.web import research_if as research
from nomarr.interfaces.api.web import research_moods_if as research_moods
from nomarr.interfaces.api.web import seasonal_if as seasonal
from nomarr.interfaces.api.web import song_mix_if as song_mix
from nomarr.interfaces.api.web import songs_if as songs
from nomarr.interfaces.api.web import tag_curation_if as tag_curation
from nomarr.interfaces.api.web import tags_if as tags
from nomarr.interfaces.api.web import text_search_if as text_search
from nomarr.interfaces.api.web import vectors_if as vectors

# Create combined router with /api/web prefix for all browser-facing endpoints
router = APIRouter(prefix="/api/web")

# Include all web UI routers
router.include_router(admin.router)
router.include_router(auth.router)
router.include_router(analytics.router)
router.include_router(api_key.router)
router.include_router(calibration.router)
router.include_router(research.router)
router.include_router(research_compare.router)
router.include_router(research_duels.router)
router.include_router(research_moods.router)
router.include_router(config.router)
router.include_router(events.router)
router.include_router(preferences.router)
router.include_router(fs.router)
router.include_router(info.router)
router.include_router(library.router)
router.include_router(library_map.router)
router.include_router(songs.router)
router.include_router(song_mix.router)
router.include_router(library_scan.router)
router.include_router(metadata.router)
router.include_router(ml.router)
router.include_router(mood_mix.router)
router.include_router(text_search.router)
router.include_router(navidrome.router)
router.include_router(playlist_import.router)
router.include_router(tag_curation.router)
router.include_router(genre_sound.router)
router.include_router(seasonal.router)
router.include_router(format_conversion.router)
router.include_router(lidarr.router)
router.include_router(duplicates.router)
router.include_router(tags.router)
router.include_router(vectors.router)
