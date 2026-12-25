"""Find songs with the same KIND of a mood as a seed song ("happy, but the same happy").

Candidates are songs that carry the mood in their Nomarr mood tags (``nom:mood-regular`` or stronger),
ranked by the cosine between the seed's and their medoid contribution vector for that mood
(see ``ml_mood_subspace_comp``). The seed itself and copies of it are left out and library copies of
one song (same normalized title + artist) appear once. The seed need not carry the mood.

Without a seed there is no kind of the mood to rank by: the songs whose mood is strongest (``nom:mood-strict``)
come first and are drawn at random, so making the mix again gives other songs.
"""

from __future__ import annotations

import logging
import random
from typing import TYPE_CHECKING, TypedDict

import numpy as np

from nomarr.components.ml.segmentation.ml_mood_subspace_comp import MOODS
from nomarr.components.navidrome.artist_rerank_comp import (
    DEFAULT_ARTIST_REPEAT_STEP,
    artist_repeat_step,
    rerank_by_artist,
)
from nomarr.components.navidrome.descriptor_match_comp import artist_key, descriptor_for_locator, same_song_key
from nomarr.components.navidrome.mood_seed_comp import DEFAULT_SEED_HALF_LIFE_DAYS, seed_weights, weighted_medoid
from nomarr.components.tagging.mood_gate_comp import songs_with_mood

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Sequence

    from nomarr.components.ml.segmentation.ml_mood_subspace_comp import MoodSubspaceIndex
    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.workflows.navidrome.find_similar_tracks_wf import SimilarTrackResult

logger = logging.getLogger(__name__)


class MoodMixSeedError(ValueError):
    """The seed is not in the mood subspace index (analysed after the last build, or no audible patches)."""


class MoodMixUnavailableError(RuntimeError):
    """The mix cannot be made: the mood has no registered tag label to gate candidates by."""


def find_mood_mix(
    seed: SongIdentity,
    mood: str,
    count: int,
    index: MoodSubspaceIndex,
    db: Database,
    artist_repeat_share: float = DEFAULT_ARTIST_REPEAT_STEP,
    kept_out: tuple[str, ...] = (),
    talk: frozenset[SongIdentity] = frozenset(),
) -> list[SimilarTrackResult]:
    """Up to *count* songs carrying *mood* whose medoid for it is closest to the seed's, best first.

    Songs confirmed for a season in *kept_out* are left out (they belong in their season's mix). So are songs in
    *talk* (recordings of people talking), unless the seed is one.

    Raises:
        ValueError: *mood* is not one of the five moods.
        MoodMixSeedError: the seed is not in *index*.
        MoodMixUnavailableError: the mood's tag label is unknown, so candidates cannot be gated.

    """
    _check_mood(mood)
    if seed not in index.position:
        msg = "The seed has no mood subspace entry yet (analysed after the last index build)."
        raise MoodMixSeedError(msg)
    return _rank_mix(
        seed,
        mood,
        count,
        index,
        db,
        _carriers(db, mood, kept_out, frozenset() if seed in talk else talk),
        artist_repeat_share,
    )


def find_strongest_mood_songs(
    mood: str,
    count: int,
    db: Database,
    artist_repeat_share: float = DEFAULT_ARTIST_REPEAT_STEP,
    kept_out: tuple[str, ...] = (),
    rng: random.Random | None = None,
    talk: frozenset[SongIdentity] = frozenset(),
) -> list[TrackDescriptor]:
    """Up to *count* songs that have the most of *mood*: a random draw from its strict tier, then from the regular one.

    The tiers are all that is stored about how much of a mood a song has, so songs of one tier are equals here.
    *kept_out* as in :func:`find_mood_mix`; songs in *talk* are always left out (there is no seed). *rng* is for tests.

    Raises:
        ValueError: *mood* is not one of the five moods.
        MoodMixUnavailableError: the mood's tag label is unknown, so candidates cannot be gated.

    """
    _check_mood(mood)
    carriers = _carriers(db, mood, kept_out, talk)
    strongest = carriers & (songs_with_mood(db, mood, strongest=True) or set())
    rng = rng or random.Random()  # a shuffle of songs, nothing secret
    ordered: list[SongIdentity] = []
    for tier in (strongest, carriers - strongest):
        songs = sorted(tier, key=lambda song: (song.library.library_uuid, song.normalized_path))
        rng.shuffle(songs)
        ordered += songs
    step = artist_repeat_step(count, artist_repeat_share)
    distinct = (descriptor for _, descriptor in _distinct_songs(db, ordered, set()))
    output = rerank_by_artist(distinct, lambda d: artist_key(d["artist"]), count, step)
    logger.info("find_strongest_mood_songs: mood=%s requested=%d returned=%d", mood, count, len(output))
    return output


def _distinct_songs(
    db: Database, songs: Iterable[SongIdentity], seen: set[tuple[str, str]]
) -> Iterator[tuple[int, TrackDescriptor]]:
    """``(place in songs, descriptor)`` of each song that still exists, library copies of one song only once.

    *seen* holds the same-song keys to leave out from the start.
    """
    for place, song in enumerate(songs):
        descriptor = descriptor_for_locator(db, song)
        if descriptor is None:
            continue
        key = same_song_key(descriptor["title"], descriptor["artist"])
        if key is not None:
            if key in seen:
                continue
            seen.add(key)
        yield place, descriptor


def _check_mood(mood: str) -> None:
    if mood not in MOODS:
        msg = f"Unknown mood {mood!r}; expected one of {', '.join(MOODS)}."
        raise ValueError(msg)


def _carriers(db: Database, mood: str, kept_out: tuple[str, ...], talk: frozenset[SongIdentity]) -> set[SongIdentity]:
    """Songs carrying *mood*, less those confirmed for a season in *kept_out* and those in *talk*.

    The one place mood mixes decide it; a history mix takes its seeds from these songs too.
    """
    carriers = songs_with_mood(db, mood)
    if carriers is None:
        msg = f"No registered tag label for the {mood} head; cannot tell which songs carry the mood."
        raise MoodMixUnavailableError(msg)
    if kept_out:
        carriers = carriers - _seasonal_songs(db, kept_out)
    return carriers - talk


def _seasonal_songs(db: Database, seasons: tuple[str, ...]) -> set[SongIdentity]:
    """Every song confirmed for one of *seasons*."""
    return set(db.seasonal.list_confirmed(seasons))


def _rank_mix(
    seed: SongIdentity,
    mood: str,
    count: int,
    index: MoodSubspaceIndex,
    db: Database,
    carriers: set[SongIdentity],
    artist_repeat_share: float,
) -> list[SimilarTrackResult]:
    """Rank the carriers by cosine to the seed's medoid for *mood*; the seed is in *index*."""
    seed_position = index.position[seed]
    positions = np.array(
        sorted({index.position[song] for song in carriers if song in index.position} - {seed_position}),
        dtype=np.int64,
    )
    if positions.size == 0:
        return []
    scores = index.scores(seed_position, mood)[positions]
    order = np.argsort(-scores, kind="stable")

    seen: set[tuple[str, str]] = set()
    seed_descriptor = descriptor_for_locator(db, seed)
    if seed_descriptor is not None:
        seed_key = same_song_key(seed_descriptor["title"], seed_descriptor["artist"])
        if seed_key is not None:
            seen.add(seed_key)

    def distinct_results() -> Iterator[SimilarTrackResult]:
        ranked = (index.keys[int(position)] for position in positions[order])
        for place, descriptor in _distinct_songs(db, ranked, seen):
            score = float(scores[order[place]])
            yield {**descriptor, "score": min(1.0, max(-1.0, score))}  # float16 medoids can round past 1

    # The universal artist rule (artist_rerank_comp): each artist's next song moves back per song taken.
    step = artist_repeat_step(count, artist_repeat_share)
    output = rerank_by_artist(distinct_results(), lambda r: artist_key(r["artist"]), count, step)
    logger.info("find_mood_mix: mood=%s requested=%d returned=%d", mood, count, len(output))
    return output


class MoodMixNoHistoryError(ValueError):
    """No song carrying the mood was played in the last year, so there is no seed."""


class MoodHistoryEntry(TypedDict):
    """One played track: its portable descriptor, play times of the last 28 days, and its play count for the year."""

    track: TrackDescriptor
    play_times: list[float]
    playcount: int


class MoodMixFromHistory(TypedDict):
    """A mix seeded from listening history, with the chosen seed and the window that chose it."""

    songs: list[SimilarTrackResult]
    seed: TrackDescriptor | None
    window_days: int


def find_mood_mix_from_history(
    history: Sequence[MoodHistoryEntry],
    mood: str,
    count: int,
    index: MoodSubspaceIndex,
    db: Database,
    *,
    now: float,
    half_life_days: float = DEFAULT_SEED_HALF_LIFE_DAYS,
    artist_repeat_share: float = DEFAULT_ARTIST_REPEAT_STEP,
    kept_out: tuple[str, ...] = (),
    talk: frozenset[SongIdentity] = frozenset(),
) -> MoodMixFromHistory:
    """A mood mix seeded by the weighted medoid of the user's recent plays that carry *mood* (``mood_seed_comp``).

    History tracks are matched to songs carrying the mood by normalized title + artist (the same key
    that marks library copies of one song), read for those songs in one batch; nothing is resolved
    one descriptor at a time. Songs not yet in the index cannot be seeds.

    Raises:
        ValueError: *mood* is not one of the five moods.
        MoodMixUnavailableError: the mood's tag label is unknown, so candidates cannot be gated.
        MoodMixNoHistoryError: no song carrying the mood was played in the last year.

    """
    _check_mood(mood)
    carriers = _carriers(db, mood, kept_out, talk)
    by_key = _indexed_carriers_by_key(db, carriers, index)

    plays: dict[SongIdentity, tuple[list[float], int]] = {}
    for entry in history:
        key = same_song_key(entry["track"].get("title", ""), entry["track"].get("artist", ""))
        song = by_key.get(key) if key is not None else None
        if song is None:
            continue
        times, playcount = plays.get(song, ([], 0))
        plays[song] = ([*times, *entry["play_times"]], playcount + entry["playcount"])

    chosen = seed_weights(plays, now, half_life_days)
    if chosen is None:
        msg = f"No song carrying {mood} was played in the last year."
        raise MoodMixNoHistoryError(msg)
    weights, window_days = chosen
    songs = sorted(weights, key=lambda song: song.normalized_path)
    column = MOODS.index(mood)
    vectors = np.asarray(index.medoids[[index.position[song] for song in songs], column], dtype=np.float32)
    seed = songs[weighted_medoid(vectors, np.array([weights[song] for song in songs]))]

    output = _rank_mix(seed, mood, count, index, db, carriers, artist_repeat_share)
    logger.info(
        "find_mood_mix_from_history: mood=%s window=%dd seed_songs=%d seed=%s",
        mood,
        window_days,
        len(songs),
        seed.normalized_path,
    )
    return MoodMixFromHistory(songs=output, seed=descriptor_for_locator(db, seed), window_days=window_days)


def _indexed_carriers_by_key(
    db: Database, carriers: set[SongIdentity], index: MoodSubspaceIndex
) -> dict[tuple[str, str], SongIdentity]:
    """Same-song key -> one indexed song carrying the mood (the lowest path among library copies)."""
    indexed = sorted((song for song in carriers if song in index.position), key=lambda song: song.normalized_path)
    titles = db.library.list_song_tags_for_songs(indexed, name_starts_with="title")
    artists = db.library.list_song_tags_for_songs(indexed, name_starts_with="artist")
    by_key: dict[tuple[str, str], SongIdentity] = {}
    for song in indexed:
        title = next((str(a.value) for a in titles.get(song, ()) if a.name == "title"), "")
        artist = next((str(a.value) for a in artists.get(song, ()) if a.name == "artist"), "")
        key = same_song_key(title, artist)
        if key is not None:
            by_key.setdefault(key, song)
    return by_key
