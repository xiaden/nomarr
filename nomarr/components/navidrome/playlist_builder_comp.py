"""Personal playlist builders from taste profiles and play history.

Each public function builds one playlist type via ANN search against the cold
vector collection. Search results arrive as typed
:class:`~nomarr.helpers.dataclasses.vector_dataclass.VectorMatch` values carrying a
UUID-bearing :class:`~nomarr.helpers.dataclasses.song_command_dataclass.SongIdentity`
locator. Builders emit the opaque ``nom1`` SongLocator token for each selected
track (never a generated integer ``songs.id``/``file_id``); nd_id resolution is the
interface layer's responsibility.
"""

from __future__ import annotations

import logging
import math
import random
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.navidrome.artist_rerank_comp import artist_repeat_step, rerank_by_artist
from nomarr.components.navidrome.genre_family_comp import assign_families, parse_families
from nomarr.components.playlist_import.metadata_normalizer_comp import normalize_artist, normalize_title
from nomarr.helpers.constants.navidrome_limits import GENRE_MIN_SONGS, GENRE_PLAYLISTS_MAX
from nomarr.helpers.constants.seasons import SEASONS
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.navidrome_dto import (
    NavidromePersonalPlaylistContext,
    NavidromePersonalPlaylistEntry,
)
from nomarr.helpers.song_locator_codec import SongLocatorFormatError, decode_song_locator, encode_song_locator
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from nomarr.helpers.dataclasses.vector_dataclass import VectorMatch
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_MS_PER_DAY: float = 86_400_000.0


def _resolve_token(db: Database, token: str) -> SongIdentity | None:
    """Resolve an opaque locator token to its UUID-bearing ``SongIdentity``."""
    try:
        payload = decode_song_locator(token)
    except SongLocatorFormatError:
        return None
    library = db.library.get_library_by_uuid(payload.library_uuid)
    if library is None:
        return None
    identity = LibraryIdentity(
        library_uuid=library.library_uuid or payload.library_uuid,
        name=library.name,
        root_path=library.root_path,
    )
    return SongIdentity(library=identity, normalized_path=payload.path)


def _match_tokens(db: Database, matches: Sequence[VectorMatch]) -> list[tuple[VectorMatch, str]]:
    """ANN matches whose song still exists, with their opaque tokens, in rank order (one read per library)."""
    by_library: dict[str, list[SongIdentity]] = {}
    for match in matches:
        by_library.setdefault(match.song.library.library_uuid, []).append(match.song)
    present: set[tuple[str, str]] = set()
    for library_uuid, songs in by_library.items():
        present.update((library_uuid, song.normalized_path) for song in db.library.list_songs_by_identity(songs))
    return [
        (match, encode_song_locator(match.song))
        for match in matches
        if (match.song.library.library_uuid, match.song.normalized_path) in present
    ]


def _tag_values_for_locators(
    db: Database,
    locators: Sequence[SongIdentity],
    name: str,
) -> dict[SongIdentity, set[str]]:
    """Batch-read one tag's values per locator through the authoritative facade."""
    if not locators:
        return {}
    assignments = db.library.list_song_tags_for_songs(list(locators), name_starts_with=name)
    return {
        locator: {str(assignment.value) for assignment in assigns if assignment.name == name}
        for locator, assigns in assignments.items()
    }


def _artist_names(db: Database, locators: Sequence[SongIdentity]) -> dict[SongIdentity, set[str]]:
    """Normalized artist names per locator, from both the ``artist`` and ``artists`` tags."""
    if not locators:
        return {}
    assignments = db.library.list_song_tags_for_songs(list(locators), name_starts_with="artist")
    return {
        locator: {
            normalize_artist(str(assignment.value))
            for assignment in assigns
            if assignment.name in ("artist", "artists") and str(assignment.value).strip()
        }
        for locator, assigns in assignments.items()
    }


def _title_artist(db: Database, locators: Sequence[SongIdentity]) -> dict[SongIdentity, tuple[str, str]]:
    """Normalized (title, artist) per locator; either may be empty when its tag is missing."""
    if not locators:
        return {}
    titles = db.library.list_song_tags_for_songs(list(locators), name_starts_with="title")
    artists = db.library.list_song_tags_for_songs(list(locators), name_starts_with="artist")
    out: dict[SongIdentity, tuple[str, str]] = {}
    for locator in {*titles, *artists}:
        title = next((str(a.value) for a in titles.get(locator, ()) if a.name == "title"), "")
        artist = next((str(a.value) for a in artists.get(locator, ()) if a.name == "artist"), "")
        out[locator] = (normalize_title(title) if title else "", normalize_artist(artist) if artist else "")
    return out


def _same_song_key(names: dict[SongIdentity, tuple[str, str]], locator: SongIdentity) -> tuple[str, str] | None:
    """Library copies of one song share a normalized title + artist; ``None`` when either is missing."""
    title, artist = names.get(locator, ("", ""))
    return (title, artist) if title and artist else None


def _distinct_songs(
    db: Database,
    picks: Sequence[tuple[SongIdentity, str]],
    limit: int,
    exclude: Sequence[tuple[SongIdentity, str]] = (),
    *,
    artist_step: int | None,
) -> list[tuple[SongIdentity, str]]:
    """Keep the first copy of each song, in rank order, up to ``limit``, re-ranked by artist.

    Library copies of one song (duplicate files or editions) share a normalized title +
    artist; only the best-ranked copy is kept. Picks in ``exclude`` (and every copy of their
    songs) are dropped. Then the universal artist rule (``artist_rerank_comp``) pushes each
    artist's next song back ``artist_step`` places per song already taken from them; ``None``
    keeps rank order.
    """
    names = _title_artist(db, [locator for locator, _ in [*picks, *exclude]])
    seen_tokens = {token for _, token in exclude}
    seen_keys = {key for locator, _ in exclude if (key := _same_song_key(names, locator)) is not None}
    distinct: list[tuple[SongIdentity, str]] = []
    for locator, token in picks:
        key = _same_song_key(names, locator)
        if token in seen_tokens or (key is not None and key in seen_keys):
            continue
        seen_tokens.add(token)
        if key is not None:
            seen_keys.add(key)
        distinct.append((locator, token))
    if artist_step is None:
        return distinct[:limit]
    return rerank_by_artist(distinct, lambda pick: _artist_of(names, pick), limit, artist_step)


def _artist_step(ctx: NavidromePersonalPlaylistContext) -> int:
    """Places an artist's next song moves back per song already in the playlist."""
    return artist_repeat_step(ctx["max_songs"], ctx["artist_repeat_step"])


def _artist_of(names: dict[SongIdentity, tuple[str, str]], pick: tuple[SongIdentity, str]) -> str:
    return names.get(pick[0], ("", ""))[1]


def _tokens(picks: Sequence[tuple[SongIdentity, str]]) -> list[str]:
    return [token for _, token in picks]


def _seasonal_filter(ctx: NavidromePersonalPlaylistContext) -> SeasonalFilter | None:
    """Everyday mixes leave out songs confirmed for a kept-out season (none when the request lets them in)."""
    return SeasonalFilter.leaving_out(ctx["kept_out"])


def _ann_search_cold(
    db: Database,
    backbone_id: str,
    centroid: list[float],
    max_songs: int,
    fetch_multiplier: int,
    seasonal: SeasonalFilter | None = None,
    leave_out: Collection[SongIdentity] = (),
) -> tuple[VectorMatch, ...] | None:
    """Run ANN search on cold vectors; returns matches or ``None`` if empty."""
    counts = db.ml.embedding_counts(backbone_id)
    if counts.cold_count == 0:
        return None

    fetch_limit = max_songs * fetch_multiplier
    return db.ml.search_similar_vectors(
        backbone_id,
        centroid,
        limit=fetch_limit,
        seasonal=seasonal,
        leave_out=leave_out,
    )


def _search_all_clusters(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
    fetch_multiplier: int,
    seasonal: SeasonalFilter | None = None,
) -> list[VectorMatch] | None:
    """Run ANN search across every taste cluster and merge the results into one deduplicated pool, best score first.

    The songs searched follow the request's seasonal setting (``_seasonal_filter``) unless *seasonal* names
    another narrowing (a season's own mix). Talk (``ctx["leave_out"]``) is left out of every search.
    """
    seasonal = seasonal or _seasonal_filter(ctx)
    best: dict[SongIdentity, VectorMatch] = {}
    any_searched = False
    for cluster in ctx["clusters"]:
        raw = _ann_search_cold(
            db,
            ctx["backbone_id"],
            cluster["centroid"],
            ctx["max_songs"],
            fetch_multiplier=fetch_multiplier,
            seasonal=seasonal,
            leave_out=ctx["leave_out"],
        )
        if raw is None:
            continue
        any_searched = True
        for match in raw:
            if match.song not in best or match.score > best[match.song].score:
                best[match.song] = match
    if not any_searched:
        return None
    # One pool ranked by similarity, so a later cluster's better match outranks an earlier one's weaker one
    return sorted(best.values(), key=lambda match: match.score, reverse=True)


def build_familiar_playlist(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build a Familiar playlist: ANN search biased toward played tracks."""
    played = set(ctx["played_file_ids"])
    if not played:
        return []

    raw_results = _search_all_clusters(db, ctx, fetch_multiplier=5)
    if raw_results is None:
        return []

    picks: list[tuple[SongIdentity, str]] = []
    for match, token in _match_tokens(db, raw_results):
        if token in played:
            picks.append((match.song, token))
    file_ids = _tokens(_distinct_songs(db, picks, ctx["max_songs"], artist_step=_artist_step(ctx)))

    return [
        NavidromePersonalPlaylistEntry(
            playlist_type="familiar",
            playlist_name="Your Favorites",
            file_ids=file_ids,
        ),
    ]


def _discovery_picks(db: Database, ctx: NavidromePersonalPlaylistContext) -> list[tuple[SongIdentity, str]] | None:
    """Discovery's selection: best-ranked unplayed songs, one copy each."""
    played = set(ctx["played_file_ids"])

    raw_results = _search_all_clusters(db, ctx, fetch_multiplier=2)
    if raw_results is None:
        return None

    picks: list[tuple[SongIdentity, str]] = []
    for match, token in _match_tokens(db, raw_results):
        if token not in played:
            picks.append((match.song, token))
    # Another library copy of a played song is not a discovery either
    played_picks = [(loc, token) for token in played if (loc := _resolve_token(db, token)) is not None]
    return _distinct_songs(db, picks, ctx["max_songs"], exclude=played_picks, artist_step=_artist_step(ctx))


def build_discovery_playlist(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build a Discovery playlist: ANN search excluding played tracks."""
    picks = _discovery_picks(db, ctx)
    if picks is None:
        return []

    return [
        NavidromePersonalPlaylistEntry(
            playlist_type="discovery",
            playlist_name="Discover Weekly",
            file_ids=_tokens(picks),
        ),
    ]


def build_hidden_gems_playlist(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build a Hidden Gems playlist: ANN search excluding known-artist tracks.

    Songs Discovery picks for the same context are left out, so the two
    playlists never share a song.
    """
    played_locators = [
        loc for loc in (_resolve_token(db, token) for token in ctx["played_file_ids"]) if loc is not None
    ]
    known_artists: set[str] = set()
    for values in _artist_names(db, played_locators).values():
        known_artists |= values
    if not known_artists:
        logger.debug("[navidrome] No known artists for hidden gems, falling back to discovery-style")

    raw_results = _search_all_clusters(db, ctx, fetch_multiplier=3)
    if raw_results is None:
        return []

    candidates = _match_tokens(db, raw_results)

    if known_artists:
        candidate_artists = _artist_names(db, [match.song for match, _ in candidates])
        candidates = [
            (match, token)
            for match, token in candidates
            if not (candidate_artists.get(match.song, set()) & known_artists)
        ]

    discovery = _discovery_picks(db, ctx) or []
    picks = [(match.song, token) for match, token in candidates]
    file_ids = _tokens(_distinct_songs(db, picks, ctx["max_songs"], exclude=discovery, artist_step=_artist_step(ctx)))

    return [
        NavidromePersonalPlaylistEntry(
            playlist_type="hidden_gems",
            playlist_name="Hidden Gems",
            file_ids=file_ids,
        ),
    ]


def build_universal_playlist(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build a diversified playlist via ANN search with stride sampling."""
    raw_results = _search_all_clusters(db, ctx, fetch_multiplier=3)
    if raw_results is None:
        return []

    picks = [(match.song, token) for match, token in _match_tokens(db, raw_results)]
    distinct = _distinct_songs(db, picks, len(picks), artist_step=None)
    names = _title_artist(db, [locator for locator, _ in distinct])
    stride = max(1, len(distinct) // ctx["max_songs"])
    # Re-rank the whole pool before stride sampling; the push-back is scaled by the stride so
    # it means the same number of places in the finished playlist as in the other types.
    reranked = rerank_by_artist(
        distinct, lambda pick: _artist_of(names, pick), len(distinct), _artist_step(ctx) * stride
    )
    adapted_file_ids = _tokens(reranked)

    file_ids: list[str] = []
    if adapted_file_ids:
        sampled = adapted_file_ids[::stride][: ctx["max_songs"]]
        random.shuffle(sampled)
        file_ids = sampled

    return [
        NavidromePersonalPlaylistEntry(
            playlist_type="universal",
            playlist_name="Your Mix",
            file_ids=file_ids,
        ),
    ]


def build_genre_playlists(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build one playlist per genre family (``genre_family_comp``) from recency-weighted family centroids."""
    played_tracks = ctx["played_tracks"]
    if not played_tracks:
        return []

    played_file_ids = ctx["played_file_ids"]

    counts = db.ml.embedding_counts(ctx["backbone_id"])
    if counts.cold_count == 0:
        return []

    # Resolve each opaque played token to its authoritative SongIdentity and read
    # the cold-tier stored vector via db.ml. No raw song_id / embedding row access.
    token_to_song: dict[str, SongIdentity] = {}
    vector_map: dict[str, list[float]] = {}
    for token in played_file_ids:
        if token in vector_map:
            continue
        song = _resolve_token(db, token)
        if song is None:
            continue
        song_vector = db.ml.get_song_vector(ctx["backbone_id"], song)
        if song_vector is not None:
            token_to_song[token] = song
            vector_map[token] = list(song_vector.vector)

    if not vector_map:
        return []

    file_genres = _tag_values_for_locators(db, list(token_to_song.values()), "genre")

    now_ms_val = now_ms().value
    half_life = ctx["half_life_days"]
    decay_lambda = math.log(2) / half_life
    fallback_days = half_life * 2

    weighted_plays: list[tuple[SongIdentity, float, list[float]]] = []
    for play in played_tracks:
        pid = play["file_id"]
        if pid is None or pid not in vector_map:
            continue
        last_ms = play["last_played"]
        days_since = (now_ms_val - last_ms) / _MS_PER_DAY if last_ms is not None else fallback_days
        weight = math.log(1 + play["playcount"]) * math.exp(-decay_lambda * days_since)
        weighted_plays.append((token_to_song[pid], weight, vector_map[pid]))

    weight_by_song: dict[SongIdentity, float] = {}
    for song, weight, _ in weighted_plays:
        weight_by_song[song] = weight_by_song.get(song, 0.0) + weight
    family_of = assign_families(
        {song: file_genres.get(song, set()) for song in weight_by_song},
        weight_by_song,
        parse_families(ctx["genre_families"]),
    )

    # A play counts once per family, however many of the family's tags its song carries.
    genre_data: dict[str, list[tuple[float, list[float]]]] = {}
    for song, weight, vec in weighted_plays:
        for family in {family_of[genre] for genre in file_genres.get(song, set())}:
            genre_data.setdefault(family, []).append((weight, vec))

    if not genre_data:
        logger.debug("[navidrome] No genre affinities found for user; skipping genre playlists")
        return []

    effective_max = min(ctx["max_genre_playlists"], GENRE_PLAYLISTS_MAX)
    genre_affinity = {g: sum(w for w, _ in wv) for g, wv in genre_data.items()}
    top_genres = sorted(genre_affinity, key=lambda g: genre_affinity[g], reverse=True)[:effective_max]

    genre_centroids: dict[str, list[float]] = {}
    for genre in top_genres:
        wv_pairs = genre_data[genre]
        arr = np.asarray([v for _, v in wv_pairs], dtype=np.float64)
        w_arr = np.asarray([w for w, _ in wv_pairs], dtype=np.float64)
        centroid = np.average(arr, axis=0, weights=w_arr)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        genre_centroids[genre] = centroid.tolist()

    # Deeper than max_songs so the artist cap still has other artists to draw on.
    fetch_limit = ctx["max_songs"] * 6

    playlists: list[NavidromePersonalPlaylistEntry] = []
    for genre in top_genres:
        genre_centroid = genre_centroids[genre]

        raw_results = db.ml.search_similar_vectors(
            ctx["backbone_id"],
            genre_centroid,
            limit=fetch_limit,
            seasonal=_seasonal_filter(ctx),
            leave_out=ctx["leave_out"],
        )

        if len(raw_results) < GENRE_MIN_SONGS:
            logger.debug(
                "[navidrome] Genre %r returned only %d results (<%d); skipping",
                genre,
                len(raw_results),
                GENRE_MIN_SONGS,
            )
            continue

        genre_picks = [(match.song, token) for match, token in _match_tokens(db, raw_results)]
        file_ids = _tokens(_distinct_songs(db, genre_picks, ctx["max_songs"], artist_step=_artist_step(ctx)))

        playlists.append(
            NavidromePersonalPlaylistEntry(
                playlist_type=f"genre_{genre.lower()}",
                playlist_name=f"Your {genre if genre != genre.lower() else genre.title()} Mix",
                file_ids=file_ids,
            ),
        )

    return playlists


def build_seasonal_playlist(
    db: Database,
    ctx: NavidromePersonalPlaylistContext,
) -> list[NavidromePersonalPlaylistEntry]:
    """Build a season's mix: the songs confirmed for the season, ranked by the user's taste.

    The season's songs are few, so they are ranked exactly rather than through the index; artists are spread
    like in every other mix. The mix is empty when the request names no known season.
    """
    season = ctx["season"]
    if season not in SEASONS:
        return []
    raw_results = _search_all_clusters(db, ctx, fetch_multiplier=3, seasonal=SeasonalFilter("only", (season,)))
    if raw_results is None:
        return []
    picks = [(match.song, token) for match, token in _match_tokens(db, raw_results)]
    file_ids = _tokens(_distinct_songs(db, picks, ctx["max_songs"], artist_step=_artist_step(ctx)))
    return [
        NavidromePersonalPlaylistEntry(
            playlist_type=f"seasonal_{season}",
            playlist_name=f"Your {SEASONS[season].label} Mix",
            file_ids=file_ids,
        ),
    ]
