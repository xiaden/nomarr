"""Song path: a playlist that walks from a start song to an end song through the sound space.

The walk itself is ``ml_song_path_comp``; this workflow supplies it with the vector index (one nearest-songs
query per step, the artist and same-song keys of what comes back read in one batch per round) and turns the
chosen songs into portable descriptors.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.vectors.ml_song_path_comp import PathSong, SongPathError, build_song_path, step_similarities
from nomarr.components.ml.vectors.ml_vector_math_comp import unit
from nomarr.components.navidrome.artist_rerank_comp import DEFAULT_ARTIST_REPEAT_STEP, artist_repeat_step
from nomarr.components.navidrome.descriptor_match_comp import descriptors_for_locators
from nomarr.components.navidrome.song_keys_comp import SongKeys, song_keys
from nomarr.helpers.constants.song_mix import SONG_MIX_MAX_LENGTH, SONG_PATH_MIN_LENGTH
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.workflows.song_mix.song_mix_results import SongMixResult, SongMixSeedError, to_result

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def find_song_path(
    start: SongIdentity,
    end: SongIdentity,
    length: int,
    backbone_id: str,
    db: Database,
    artist_repeat_share: float = DEFAULT_ARTIST_REPEAT_STEP,
    kept_out: tuple[str, ...] = (),
    talk: frozenset[SongIdentity] = frozenset(),
) -> list[SongMixResult]:
    """*length* songs from *start* to *end*, in order; each song's score is its cosine to the one before.

    Songs confirmed for a season in *kept_out* stay out of the path, unless *start* or *end* is
    one (then the path may pass through seasonal songs). Songs in *talk* (recordings of people talking) stay out
    of the path the same way.

    Raises:
        ValueError: the length is out of bounds, or start and end are the same song.
        SongMixSeedError: the start or end has no stored vector for the backbone, or is gone from the library.
        SongPathError: the library has too few distinct songs near the way, the start and end are opposite, or
            a song of the path was removed from the library while it was built (the path is never returned
            shorter than *length*).

    """
    if not SONG_PATH_MIN_LENGTH <= length <= SONG_MIX_MAX_LENGTH:
        msg = f"A song path has {SONG_PATH_MIN_LENGTH} to {SONG_MIX_MAX_LENGTH} songs; asked for {length}."
        raise ValueError(msg)
    if start == end:
        msg = "The start and end of a song path are the same song."
        raise ValueError(msg)
    ends = []
    for song in (start, end):
        vector = db.ml.get_song_vector(backbone_id, song, include_hot=True)
        if vector is None:
            msg = f"No {backbone_id} vector stored for {song.normalized_path}; analyse it first."
            raise SongMixSeedError(msg)
        ends.append(unit(np.asarray(vector.vector)))
    keys = song_keys(db, [start, end])
    start_song, end_song = (
        PathSong(song=song, vector=vec, artist=keys[song].artist, copy_key=keys[song].copy_key)
        for song, vec in zip((start, end), ends, strict=True)
    )
    if start_song.copy_key is not None and start_song.copy_key == end_song.copy_key:
        msg = "The start and end of a song path are copies of the same song."
        raise ValueError(msg)

    known: dict[SongIdentity, SongKeys] = dict(keys)

    seasonal = (
        SeasonalFilter("exclude", kept_out)
        if kept_out and not {start, end} & set(db.seasonal.list_confirmed(kept_out))
        else None
    )

    leave_out = frozenset() if {start, end} & talk else talk

    def search_many(queries: Sequence[np.ndarray], k: int) -> list[list[PathSong]]:
        batch = db.ml.search_neighbours_batch(
            backbone_id, np.stack(queries), limit=k, seasonal=seasonal, leave_out=leave_out
        )
        known.update(song_keys(db, [song for song in batch.songs if song not in known]))
        norms = np.linalg.norm(batch.vectors, axis=1, keepdims=True)
        vectors = batch.vectors / np.where(norms > 0, norms, 1.0)
        songs = [
            PathSong(
                song=song,
                vector=vectors[i],
                artist=known[song].artist,
                copy_key=known[song].copy_key,
            )
            for i, song in enumerate(batch.songs)
        ]
        return [[songs[int(j)] for j in hit] for hit in batch.hits]

    path = build_song_path(
        start_song,
        end_song,
        length,
        search_many,
        artist_step=artist_repeat_step(length, artist_repeat_share),
    )
    descriptors = descriptors_for_locators(db, [p.song for p in path])
    missing = [p.song for p in path if p.song not in descriptors]
    if missing:
        msg = f"{len(missing)} song(s) of the path no longer exist in the library; try again."
        if any(song in (start, end) for song in missing):
            raise SongMixSeedError(msg)
        raise SongPathError(msg)
    results = [to_result(descriptors[p.song], score) for p, score in zip(path, step_similarities(path), strict=True)]
    logger.info("find_song_path: backbone=%s length=%d returned=%d", backbone_id, length, len(results))
    return results
