"""Generate personal playlists for a Navidrome user from taste profile.

Produces multiple playlist types (Familiar, Discovery, Hidden Gems,
Universal) via vector ANN search on cold collections.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.navidrome.artist_rerank_comp import DEFAULT_ARTIST_REPEAT_STEP
from nomarr.components.navidrome.genre_family_comp import DEFAULT_GENRE_FAMILIES
from nomarr.components.navidrome.playlist_builder_comp import (
    build_discovery_playlist,
    build_familiar_playlist,
    build_genre_playlists,
    build_hidden_gems_playlist,
    build_seasonal_playlist,
    build_universal_playlist,
)
from nomarr.components.navidrome.taste_profile_comp import compute_taste_profile
from nomarr.helpers.constants.navidrome_limits import GENRE_PLAYLISTS_DEFAULT
from nomarr.helpers.dto.navidrome_dto import (
    NavidromePersonalPlaylistContext,
    NavidromePersonalPlaylistEntry,
    TrackPlayData,
)
from nomarr.helpers.song_locator_codec import encode_song_locator

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_BUILDERS = {
    "familiar": build_familiar_playlist,
    "discovery": build_discovery_playlist,
    "hidden_gems": build_hidden_gems_playlist,
    "universal": build_universal_playlist,
    "genre": build_genre_playlists,
    "seasonal": build_seasonal_playlist,
}


def generate_playlists(
    db: Database,
    *,
    user_id: str,
    top_plays: list[TrackPlayData],
    backbone_id: str,
    enabled_types: list[str],
    half_life_days: float,
    max_songs: int,
    min_songs: int,
    max_genre_playlists: int = GENRE_PLAYLISTS_DEFAULT,
    pp_max_clusters: int = 10,
    artist_repeat_step: float = DEFAULT_ARTIST_REPEAT_STEP,
    genre_families: str = DEFAULT_GENRE_FAMILIES,
    kept_out: tuple[str, ...] = (),
    season: str | None = None,
    talk: frozenset[SongIdentity] = frozenset(),
) -> list[NavidromePersonalPlaylistEntry]:
    """Generate personal playlists for *user_id* from caller-provided play history.

    Pipeline:
        1. Compute taste profile (multi-cluster) from caller-provided play history.
        2. Every play counts as already played, in rank order.
        3. Build ``NavidromePersonalPlaylistContext``.
        4. Dispatch each enabled playlist type to its component builder.
        5. Filter out playlists below ``min_songs``.

    Vector collections are per-backbone (no library_key needed).

    Args:
        db: Database instance.
        user_id: Navidrome user identifier.
        top_plays: Play history provided by the caller (e.g. Navidrome plugin).
            Each entry must include ``file_id``, ``playcount``, and ``last_played``, in rank order.
        backbone_id: Vector backbone identifier.
        enabled_types: Which playlist types to generate.
        half_life_days: Recency half-life for taste profile.
        max_songs: Maximum tracks per playlist.
        min_songs: Minimum tracks for a playlist to be kept.
        max_genre_playlists: Maximum genre-specific playlists to generate (hard cap: 25).
        pp_max_clusters: Maximum number of genre clusters for taste profile computation.
        artist_repeat_step: Artist re-ranking push-back as a share of ``max_songs``.
        genre_families: Genre family list for genre mixes (``genre_family_comp``); empty = one per tag.
        kept_out: Seasons whose confirmed songs stay out of the everyday mixes (and out of the plays their taste
            is read from). The ``seasonal`` type ignores it.
        season: The season of a ``seasonal`` mix.
        talk: Songs that are recordings of people talking; no mix of any type (the seasonal one too) holds them, and
            plays of them do not shape the taste profile.

    Returns:
        List of generated playlists, each containing ``playlist_type``,
        ``playlist_name``, and Nomarr file-reference ``file_ids``.

    """
    # Plays of seasonal songs do not shape everyday mixes (a December of carols is not the user's taste);
    # a season's own mix reads every play.
    left_out_tokens = {encode_song_locator(song) for song in talk}
    if kept_out and enabled_types != ["seasonal"]:
        left_out_tokens |= {encode_song_locator(song) for song in db.seasonal.list_confirmed(kept_out)}
    if left_out_tokens:
        top_plays = [p for p in top_plays if p["file_id"] not in left_out_tokens]

    # Step 1: Compute taste profile from caller-provided play data
    profile = compute_taste_profile(
        db=db,
        user_id=user_id,
        top_plays=top_plays,
        backbone_id=backbone_id,
        half_life_days=half_life_days,
        pp_max_clusters=pp_max_clusters,
    )
    if profile is None:
        logger.warning(
            "No taste profile for playlist generation — returning empty",
            extra={
                "user_id": user_id,
                "backbone_id": backbone_id,
            },
        )
        return []

    # Step 2: Every play counts as already played, in the rank order the API received (most played first).
    played_tracks: list[TrackPlayData] = [p for p in top_plays if p["file_id"] is not None]
    # ``file_id`` is already the opaque ``nom1`` SongLocator token; it crosses
    # the boundary unchanged (no str()/int() conversion, no generated id).
    played_file_ids: list[str] = [p["file_id"] for p in played_tracks if p["file_id"] is not None]

    # Step 3: Build context DTO
    ctx = NavidromePersonalPlaylistContext(
        backbone_id=backbone_id,
        clusters=profile["clusters"],
        max_songs=max_songs,
        played_file_ids=played_file_ids,
        played_tracks=played_tracks,
        max_genre_playlists=max_genre_playlists,
        half_life_days=half_life_days,
        artist_repeat_step=artist_repeat_step,
        genre_families=genre_families,
        kept_out=kept_out,
        season=season,
        leave_out=talk,
    )

    # Step 4: Dispatch enabled types to component builders
    playlists: list[NavidromePersonalPlaylistEntry] = []

    for playlist_type in enabled_types:
        builder = _BUILDERS.get(playlist_type)
        if builder is None:
            logger.warning(
                "Unknown playlist type '%s', skipping",
                playlist_type,
                extra={
                    "user_id": user_id,
                    "backbone_id": backbone_id,
                    "playlist_type": playlist_type,
                },
            )
            continue
        playlists.extend(builder(db, ctx))

    # Step 5: Filter out playlists below min_songs
    playlists_before_filter = len(playlists)
    playlists = [p for p in playlists if len(p["file_ids"]) >= min_songs]

    if playlists_before_filter > 0 and not playlists:
        logger.warning(
            "All generated playlists were filtered out by min_songs",
            extra={
                "user_id": user_id,
                "backbone_id": backbone_id,
                "playlists_before_filter": playlists_before_filter,
                "min_songs": min_songs,
            },
        )

    logger.info(
        "generate_playlists: user=%s, types=%s, produced=%d playlists",
        user_id,
        enabled_types,
        len(playlists),
    )
    return playlists
