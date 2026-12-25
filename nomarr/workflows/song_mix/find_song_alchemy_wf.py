"""Song alchemy: a mix steered toward songs to add and away from songs to subtract.

The target is the weighted sum of the added songs' unit vectors minus the subtracted ones' (see
``ml_song_alchemy_comp``); the mix is the nearest songs to it, with the input songs and their library copies left
out, each recording once and the shared artist rule applied.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from nomarr.components.ml.vectors.ml_song_alchemy_comp import alchemy_target
from nomarr.components.navidrome.artist_rerank_comp import (
    DEFAULT_ARTIST_REPEAT_STEP,
    artist_repeat_step,
    rerank_by_artist,
)
from nomarr.components.navidrome.descriptor_match_comp import descriptors_for_locators
from nomarr.components.navidrome.song_keys_comp import song_keys
from nomarr.helpers.constants.song_mix import (
    SONG_ALCHEMY_MAX_SEEDS,
    SONG_ALCHEMY_MAX_WEIGHT,
    SONG_ALCHEMY_MIN_WEIGHT,
    SONG_ALCHEMY_POOL_FACTOR,
    SONG_MIX_MAX_LENGTH,
)
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.workflows.song_mix.song_mix_results import SongMixResult, SongMixSeedError, to_result

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


def _vectors(
    db: Database, backbone_id: str, songs: Sequence[tuple[SongIdentity, float]], side: str
) -> list[tuple[Sequence[float], float]]:
    out: list[tuple[Sequence[float], float]] = []
    if len(songs) > SONG_ALCHEMY_MAX_SEEDS:
        msg = f"At most {SONG_ALCHEMY_MAX_SEEDS} songs can be {side}; got {len(songs)}."
        raise ValueError(msg)
    for song, weight in songs:
        if not SONG_ALCHEMY_MIN_WEIGHT <= weight <= SONG_ALCHEMY_MAX_WEIGHT:
            msg = f"A weight is between {SONG_ALCHEMY_MIN_WEIGHT} and {SONG_ALCHEMY_MAX_WEIGHT}; got {weight}."
            raise ValueError(msg)
        stored = db.ml.get_song_vector(backbone_id, song, include_hot=True)
        if stored is None:
            msg = f"No {backbone_id} vector stored for {song.normalized_path}; analyse it first."
            raise SongMixSeedError(msg)
        out.append((stored.vector, weight))
    return out


def find_song_alchemy(
    added: Sequence[tuple[SongIdentity, float]],
    subtracted: Sequence[tuple[SongIdentity, float]],
    count: int,
    backbone_id: str,
    db: Database,
    artist_repeat_share: float = DEFAULT_ARTIST_REPEAT_STEP,
    kept_out: tuple[str, ...] = (),
    talk: frozenset[SongIdentity] = frozenset(),
) -> list[SongMixResult]:
    """Up to *count* songs nearest the target of *added* minus *subtracted* ``(song, weight)``; score is cosine to it.

    Songs confirmed for a season in *kept_out* stay out of the mix, unless an added song is one
    (subtracted songs do not count). Songs in *talk* (recordings of people talking) stay out of the mix the same way.

    Raises:
        ValueError: nothing is added, too many songs, a weight or *count* out of range.
        SongMixSeedError: an input song has no stored vector for the backbone.
        AlchemyCancelledError: the added and subtracted songs cancel out.

    """
    if not 1 <= count <= SONG_MIX_MAX_LENGTH:
        msg = f"A mix has 1 to {SONG_MIX_MAX_LENGTH} songs; asked for {count}."
        raise ValueError(msg)
    if not added:
        msg = "Song alchemy needs at least one song to add."
        raise ValueError(msg)
    target = alchemy_target(
        _vectors(db, backbone_id, added, "added"), _vectors(db, backbone_id, subtracted, "subtracted")
    )
    seasonal = (
        SeasonalFilter("exclude", kept_out)
        if kept_out and not {song for song, _ in added} & set(db.seasonal.list_confirmed(kept_out))
        else None
    )
    inputs = list(dict.fromkeys(song for song, _ in [*added, *subtracted]))
    matches = db.ml.search_similar_vectors(
        backbone_id,
        target.tolist(),
        limit=SONG_ALCHEMY_POOL_FACTOR * count + len(inputs),
        min_score=-1.0,
        seasonal=seasonal,
        leave_out=frozenset() if {song for song, _ in added} & talk else talk,
    )
    input_keys = song_keys(db, inputs)
    excluded = set(inputs)
    seen = {k.copy_key for k in input_keys.values() if k.copy_key is not None}
    candidates = [m for m in matches if m.song not in excluded]
    keys = song_keys(db, [m.song for m in candidates])
    ranked = []
    for match in candidates:
        key = keys[match.song]
        if key.copy_key is not None:
            if key.copy_key in seen:
                continue
            seen.add(key.copy_key)
        ranked.append((match, key.artist))
    picked = rerank_by_artist(ranked, lambda item: item[1], count, artist_repeat_step(count, artist_repeat_share))
    descriptors = descriptors_for_locators(db, [m.song for m, _ in picked])
    results = [to_result(descriptors[m.song], m.score) for m, _ in picked if m.song in descriptors]
    logger.info(
        "find_song_alchemy: backbone=%s added=%d subtracted=%d requested=%d returned=%d",
        backbone_id,
        len(added),
        len(subtracted),
        count,
        len(results),
    )
    return results
