"""Navidrome integration service - facade for Navidrome utilities.

This service owns the Database dependency and provides methods for
Navidrome config/playlist generation without exposing DB to interfaces.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

import requests

from nomarr.components.navidrome.artist_rerank_comp import DEFAULT_ARTIST_REPEAT_STEP
from nomarr.components.navidrome.descriptor_match_comp import (
    descriptors_for_locators,
    resolve_seed_descriptors_to_files,
)
from nomarr.components.navidrome.genre_family_comp import DEFAULT_GENRE_FAMILIES
from nomarr.components.navidrome.subsonic_client_comp import SubsonicClient
from nomarr.components.navidrome.templates_comp import generate_template_files, get_template_summary
from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.components.tagging.tag_stats_comp import get_tag_value_counts
from nomarr.helpers.constants.db_batches import SONG_RESOLVE_BATCH
from nomarr.helpers.constants.navidrome_limits import (
    GENRE_PLAYLISTS_DEFAULT,
    GENRE_PLAYLISTS_MAX,
    SUBSONIC_NOT_AUTHORIZED,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto import NavidromeGeneratePlaylistsResult
from nomarr.helpers.dto.navidrome_dto import (
    GeneratePlaylistResult,
    GenerateTemplateFilesResult,
    GetTemplateSummaryResult,
    PreviewTagStatsResult,
    StaticPlaylistResult,
    TemplateSummaryItem,
    TrackPlayData,
)
from nomarr.helpers.exceptions import SubsonicApiError
from nomarr.helpers.season_windows_helper import kept_out_seasons
from nomarr.helpers.song_locator_codec import SongLocatorFormatError, decode_song_locator
from nomarr.workflows.navidrome import (
    generate_navidrome_config_workflow,
    generate_smart_playlist_workflow,
    generate_static_playlist_workflow,
    preview_smart_playlist_workflow,
    preview_tag_stats_workflow,
)
from nomarr.workflows.navidrome.find_similar_tracks_wf import find_similar_tracks
from nomarr.workflows.navidrome.generate_playlists_wf import generate_playlists

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class DescriptorResolution:
    """Track descriptors keyed by token, plus counts of the tokens that resolved to none."""

    descriptors: dict[str, TrackDescriptor]
    missing_songs: int
    refused_songs: int


if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor
    from nomarr.helpers.dto.navidrome_dto import PlaylistPreviewResult
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.workflows.navidrome.find_similar_tracks_wf import SimilarTrackResult


@dataclass
class NavidromeConfig:
    """Configuration for NavidromeFacade."""

    namespace: str


class NavidromeFacade:
    """Service for Navidrome integration (config, playlists, templates).

    Wraps workflows from workflows/navidrome/* to hide DB dependency from interfaces.
    API credentials are read live from ConfigService so changes via the web UI
    take effect without restarting the application.

    Boundary:
        - Plugin similar-track uses descriptor I/O via ``get_similar_tracks`` and
          does not depend on Nomarr-side Navidrome ID mapping tables.
        - Plugin personal playlist generation consumes descriptor payloads via
          ``generate_playlists`` + ``resolve_files_to_descriptors``.
        - Backend-managed Navidrome-ID resolution output paths are intentionally
          not exposed from this service.
    """

    def __init__(
        self,
        db: Database,
        cfg: NavidromeConfig,
        config_service: ConfigService,
        talk_songs: Callable[[], frozenset[SongIdentity]] = lambda: frozenset(),
    ) -> None:
        """Initialize Navidrome service.

        Args:
            db: Database instance
            cfg: Navidrome configuration (static settings)
            config_service: Live configuration provider (for API credentials)
            talk_songs: The songs that are recordings of people talking (left out of every list made here)

        """
        self._db = db
        self.cfg = cfg
        self._config_service = config_service
        self._talk_songs = talk_songs
        self._client: SubsonicClient | None = None
        # Track credentials used for the cached client so we can invalidate
        # when the user changes them via the web UI.
        self._client_creds: tuple[str, str] | None = None

    def preview_tag_stats(self) -> PreviewTagStatsResult:
        """Get a preview of available tags for Navidrome config generation.

        Returns:
            PreviewTagStatsResult DTO with a summary of tag names and
            counts available for smart playlist construction.

        """
        stats = preview_tag_stats_workflow(self._db)
        return PreviewTagStatsResult(stats=stats)

    def get_tag_values(self, name: str) -> list[str]:
        """Get distinct values for a specific tag name.

        Args:
            name: Tag name (e.g., 'artist', 'nom:mood-strict')

        Returns:
            Sorted list of distinct tag values as strings

        """
        value_counts = get_tag_value_counts(self._db, name)
        return sorted(str(v) for v in value_counts)

    def generate_navidrome_config(self) -> str:
        """Generate Navidrome config file content.

        Produces a Navidrome-compatible configuration snippet that exposes
        Nomarr-generated tags as custom fields for smart playlist use.

        Returns:
            String containing Navidrome configuration (TOML format).

        """
        return generate_navidrome_config_workflow(self._db)

    def preview_playlist(
        self,
        query: str,
        preview_limit: int = 10,
    ) -> PlaylistPreviewResult:
        """Preview Smart Playlist query results.

        Args:
            query: Smart playlist query string
            preview_limit: Maximum number of tracks to return

        Returns:
            PlaylistPreviewResult with track info and query metadata

        """
        return preview_smart_playlist_workflow(
            db=self._db,
            query=query,
            namespace=self.cfg.namespace,
            preview_limit=preview_limit,
        )

    def generate_playlist(
        self,
        query: str,
        playlist_name: str,
        comment: str = "",
        sort: str | None = None,
        limit: int | None = None,
    ) -> GeneratePlaylistResult:
        """Generate Navidrome Smart Playlist (.nsp) structure.

        Args:
            query: Smart playlist query string
            playlist_name: Name for the playlist
            comment: Optional comment/description
            sort: Optional sort parameter
            limit: Optional limit on number of tracks

        Returns:
            GeneratePlaylistResult DTO with .nsp structure

        """
        playlist_structure = generate_smart_playlist_workflow(
            query=query,
            playlist_name=playlist_name,
            comment=comment,
            namespace=self.cfg.namespace,
            sort=sort,
            limit=limit,
            file_names=load_file_tag_names(self._db),
        )
        return GeneratePlaylistResult(playlist_structure=playlist_structure)

    def get_template_summary(self) -> GetTemplateSummaryResult:
        """Get a list of available Navidrome playlist templates.

        Returns:
            GetTemplateSummaryResult DTO containing a list of template
            identifiers and metadata for playlist generation.

        """
        templates_list = get_template_summary()
        # Convert list of dicts to list of TemplateSummaryItem DTOs
        templates = [
            TemplateSummaryItem(template_id=t["filename"], name=t["name"], description=t["comment"])
            for t in templates_list
        ]
        return GetTemplateSummaryResult(templates=templates)

    def generate_template_files(
        self,
    ) -> GenerateTemplateFilesResult:
        """Generate playlist files from a Navidrome template.

        Returns:
            GenerateTemplateFilesResult DTO with count of generated files.

        """
        files_generated = generate_template_files()
        return GenerateTemplateFilesResult(files_generated=files_generated)

    def generate_static_playlist(
        self,
        file_ids: list[str],
        playlist_name: str = "Vector Search Playlist",
    ) -> StaticPlaylistResult:
        """Generate a static M3U playlist from opaque SongLocator tokens.

        ``file_ids`` are ``nom1`` locator tokens (never generated integer IDs);
        the workflow resolves each token to its library-relative path.

        Args:
            file_ids: Opaque SongLocator tokens (max 200).
            playlist_name: Name for the playlist header.

        Returns:
            StaticPlaylistResult with M3U content, track count, missing tokens,
            and optionally the server-side save path.

        """
        m3u_output_path: str = self._config_service.get("m3u_output_path", "")

        return generate_static_playlist_workflow(
            db=self._db,
            file_ids=file_ids,  # type: ignore[arg-type]  # opaque SongLocator tokens
            playlist_name=playlist_name,
            m3u_output_path=m3u_output_path,
        )

    # ------------------------------------------------------------------
    # API credentials (live from ConfigService)
    # ------------------------------------------------------------------

    def is_navidrome_configured(self) -> bool:
        """Check whether Navidrome credentials are fully configured.

        Returns ``True`` when the address and the API key are set. Does **not** attempt a connection.
        """
        return all(self._get_api_credentials())

    def _get_api_credentials(self) -> tuple[str, str]:
        """``(address, API key)`` read live from the settings; "" where not set."""
        return (
            str(self._config_service.get("navidrome_api_url") or ""),
            str(self._config_service.get("navidrome_api_key") or ""),
        )

    # ------------------------------------------------------------------
    # Subsonic client (lazy, invalidated on credential change)
    # ------------------------------------------------------------------

    def _get_client(self) -> SubsonicClient:
        """Get or create the Subsonic API client.

        Reads credentials live from ConfigService.  If the credentials have
        changed since the last client was created, the cached client is
        discarded and rebuilt.

        Raises:
            ValueError: If Navidrome API credentials are not configured.

        """
        if not self.is_navidrome_configured():
            msg = "Enter Navidrome's address and an API key first"
            raise ValueError(msg)
        current_creds = self._get_api_credentials()

        # Invalidate cached client if credentials changed
        if self._client is not None and self._client_creds == current_creds:
            return self._client

        self._client = SubsonicClient(*current_creds)
        self._client_creds = current_creds
        return self._client

    # ------------------------------------------------------------------
    # Rescan trigger
    # ------------------------------------------------------------------

    def trigger_rescan(self, full_scan: bool = False) -> bool:
        """Trigger a Navidrome library rescan if API is configured.

        Args:
            full_scan: If True, performs a full rescan instead of incremental.

        Returns:
            True if scan was triggered, False if not configured or on error.

        """
        try:
            client = self._get_client()
        except ValueError:
            return False
        try:
            client.start_scan(full_scan=full_scan)
            scan_type = "full" if full_scan else "incremental"
            logger.info("Triggered %s Navidrome library rescan", scan_type)
            return True
        except Exception:
            logger.exception(
                "Failed to trigger Navidrome library rescan",
                extra={"full_scan": full_scan},
            )
            return False

    def ping(self) -> tuple[bool, str]:
        """Test that Navidrome answers, takes the API key, and would let it start a rescan.

        Returns ``(ok, error)``, the error being a sentence for the user.
        """
        try:
            client = self._get_client()
        except ValueError as e:
            return False, str(e)
        try:
            client.check_admin()
            return True, ""
        except SubsonicApiError as e:
            if e.code == SUBSONIC_NOT_AUTHORIZED:
                return False, (
                    "This API key belongs to an account that is not an admin, and only an admin can start a rescan. "
                    "Make the key while signed in to Navidrome as an admin"
                )
            return False, "Navidrome did not accept the API key (check it; Navidrome must be 0.65.0 or newer)"
        except requests.RequestException:
            logger.warning("Navidrome did not answer the connection test", exc_info=True)
            return False, "Navidrome did not answer at this address"
        except Exception:
            logger.exception("Navidrome ping failed unexpectedly")
            return False, "The connection test failed; Nomarr's log has the details"

    # ------------------------------------------------------------------
    # Similarity search
    # ------------------------------------------------------------------

    def get_similar_tracks(
        self,
        seed_descriptor: dict[str, object],
        count: int,
        backbone_id: str = "effnet",
        seasonal_songs: Literal["exclude", "include"] = "exclude",
    ) -> list[SimilarTrackResult]:
        """Find tracks similar to a seed descriptor via vector ANN search.

        Args:
            seed_descriptor: Portable seed descriptor from Navidrome plugin.
            count: Maximum number of similar tracks to return.
            backbone_id: Vector backbone identifier.
            seasonal_songs: ``exclude`` leaves out songs of the seasons kept out of everyday mixes, unless the seed is one.

        Returns:
            List of similar tracks as portable descriptors plus score.

        Raises:
            ValueError: If seed descriptor cannot resolve or no vector exists.

        """
        return find_similar_tracks(
            seed_descriptor=cast("TrackDescriptor", seed_descriptor),
            count=count,
            backbone_id=backbone_id,
            db=self._db,
            artist_repeat_share=self._config_service.get("pp_artist_repeat_step", DEFAULT_ARTIST_REPEAT_STEP),
            kept_out=kept_out_seasons(self._config_service.get("seasonal_kept_out"), seasonal_songs),
            talk=self._talk_songs(),
        )

    # ------------------------------------------------------------------
    # Playlist generation
    # ------------------------------------------------------------------

    def generate_playlists(
        self,
        user_id: str,
        top_plays: list[TrackPlayData],
        *,
        enabled_types: list[str],
        max_songs: int | None = None,
        min_songs: int | None = None,
        max_genre_playlists: int | None = None,
        max_clusters: int | None = None,
        seasonal_songs: Literal["exclude", "include"] = "exclude",
        season: str | None = None,
    ) -> NavidromeGeneratePlaylistsResult:
        """Generate personal playlists for a Navidrome user.

        Reads backbone and ``pp_*`` playlist config from
        ``ConfigService``, then delegates to the playlist generation workflow.
        Vector collections are per-backbone (not per-library), so no
        ``library_key`` config read is needed.

        Args:
            user_id: Navidrome user identifier.
            top_plays: Play history provided by the caller (e.g. the Navidrome plugin).
                Each entry must include ``file_id``, ``playcount``, and ``last_played``.
            enabled_types: Playlist types to build (the plugin asks for one per call).
            max_songs: Override for max songs per playlist. Falls back to config.
            min_songs: Override for min songs per playlist. Falls back to config.
            max_genre_playlists: Override for max genre playlists (1-25). Falls back to config.
            max_clusters: Override for max clusters (1-25). Falls back to config.
            seasonal_songs: ``exclude`` leaves songs of the kept-out seasons out of the everyday mixes.
            season: The season of a ``seasonal`` mix.

        Returns:
            DTO containing playlist generation status and generated playlists.

        """
        backbone_id: str = self._config_service.get("pp_backbone_id", "effnet")

        resolved_max_songs = max_songs if max_songs is not None else self._config_service.get("pp_max_songs", 50)
        resolved_min_songs = min_songs if min_songs is not None else self._config_service.get("pp_min_songs", 10)
        resolved_max_genre_playlists = min(
            max_genre_playlists
            if max_genre_playlists is not None
            else self._config_service.get("pp_max_genre_playlists", GENRE_PLAYLISTS_DEFAULT),
            GENRE_PLAYLISTS_MAX,
        )
        resolved_max_clusters: int = (
            max_clusters if max_clusters is not None else self._config_service.get("pp_max_clusters", 10)
        )

        playlists = generate_playlists(
            db=self._db,
            user_id=user_id,
            top_plays=top_plays,
            backbone_id=backbone_id,
            enabled_types=enabled_types,
            half_life_days=self._config_service.get("pp_half_life_days", 30.0),
            max_songs=resolved_max_songs,
            min_songs=resolved_min_songs,
            max_genre_playlists=resolved_max_genre_playlists,
            pp_max_clusters=resolved_max_clusters,
            artist_repeat_step=self._config_service.get("pp_artist_repeat_step", DEFAULT_ARTIST_REPEAT_STEP),
            genre_families=self._config_service.get("pp_genre_families", DEFAULT_GENRE_FAMILIES),
            kept_out=kept_out_seasons(self._config_service.get("seasonal_kept_out"), seasonal_songs),
            season=season,
            talk=self._talk_songs(),
        )

        if playlists:
            result = NavidromeGeneratePlaylistsResult(status="ok", message="", playlists=playlists)
        else:
            result = NavidromeGeneratePlaylistsResult(
                status="no_data",
                message="No taste profile or no playlists generated",
                playlists=[],
            )

        return result

    def resolve_files_to_descriptors(self, file_ids: list[str]) -> DescriptorResolution:
        """Resolve opaque SongLocator tokens to portable track descriptors.

        Each token is strictly decoded to a UUID-bearing ``SongIdentity`` through
        the canonical codec and the library UUID is resolved against the owning
        facade. Each returned descriptor is keyed by its original token; the
        tokens that resolve to none are counted: ``refused_songs`` for malformed
        tokens, ``missing_songs`` for well-formed tokens naming no library or song.
        An error while building a descriptor propagates.
        """
        libraries: dict[str, LibraryIdentity | None] = {}
        token_by_locator: dict[SongIdentity, str] = {}
        refused = missing = 0
        for token in dict.fromkeys(file_ids):
            try:
                locator = self._locator_for_token(token, libraries)
            except SongLocatorFormatError:
                refused += 1
                continue
            if locator is None:
                missing += 1
                continue
            token_by_locator.setdefault(locator, token)

        # Chunked so one read never binds more parameters than the database allows.
        found: dict[SongIdentity, TrackDescriptor] = {}
        locators = list(token_by_locator)
        for start in range(0, len(locators), SONG_RESOLVE_BATCH):
            found.update(descriptors_for_locators(self._db, locators[start : start + SONG_RESOLVE_BATCH]))

        descriptors: dict[str, TrackDescriptor] = {}
        for locator, token in token_by_locator.items():
            descriptor = found.get(locator)
            if descriptor is None:
                missing += 1
            else:
                descriptors[token] = descriptor
        return DescriptorResolution(descriptors=descriptors, missing_songs=missing, refused_songs=refused)

    def resolve_descriptors_to_tokens(self, descriptors: Sequence[TrackDescriptor]) -> list[str | None]:
        """``resolve_descriptor_to_token`` for many descriptors in input order, reading the library in batches."""
        return [token for token, _status in resolve_seed_descriptors_to_files(self._db, descriptors)]

    def _locator_for_token(self, token: str, libraries: dict[str, LibraryIdentity | None]) -> SongIdentity | None:
        """Strictly decode a locator token and resolve its owning library (None when the library is unknown).

        ``libraries`` caches each library UUID's identity so a batch reads every library once.
        """
        payload = decode_song_locator(token)  # SongLocatorFormatError for a malformed token
        if payload.library_uuid not in libraries:
            library = self._db.library.get_library_by_uuid(payload.library_uuid)
            libraries[payload.library_uuid] = (
                None
                if library is None
                else LibraryIdentity(
                    library_uuid=library.library_uuid or payload.library_uuid,
                    name=library.name,
                    root_path=library.root_path,
                )
            )
        identity = libraries[payload.library_uuid]
        return None if identity is None else SongIdentity(library=identity, normalized_path=payload.path)
