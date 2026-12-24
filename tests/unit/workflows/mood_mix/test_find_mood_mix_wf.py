"""Mood mix ranking: which songs may appear, in what order, and how often.

Proves the requirements of a mood mix:
- only songs that carry the mood in their Nomarr mood tags are candidates (the seed need not carry it);
- candidates rank by cosine of their medoid for the mood to the seed's;
- the seed and copies of it (same normalized title + artist) never appear, and library copies of one
  song appear once (as similar-track does);
- an unknown mood and a seed missing from the index are refused.
"""

from __future__ import annotations

import random
from types import SimpleNamespace

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_mood_subspace_comp import MOODS, MoodSubspaceIndex
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.workflows.mood_mix import (
    MoodMixNoHistoryError,
    MoodMixSeedError,
    MoodMixUnavailableError,
    find_mood_mix,
    find_mood_mix_from_history,
    find_strongest_mood_songs,
)
from nomarr.workflows.mood_mix import find_mood_mix_wf as wf

HAPPY = MOODS.index("happy")


def _song(name: str) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=f"{name}.flac")


def _index(angles: dict[str, float]) -> MoodSubspaceIndex:
    """Songs whose happy medoid is the unit vector at the given angle (cosine to the 0-degree seed = cos(angle))."""
    keys = [_song(name) for name in angles]
    medoids = np.zeros((len(keys), len(MOODS), 100), dtype=np.float16)
    for i, angle in enumerate(angles.values()):
        medoids[i, HAPPY, 0], medoids[i, HAPPY, 1] = np.cos(angle), np.sin(angle)
    return MoodSubspaceIndex(keys=keys, medoids=medoids, built_at_ms=1)


@pytest.fixture
def library(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Titles/artists by song name, and the set of songs carrying the mood (patched into the workflow)."""
    state: dict[str, object] = {"titles": {}, "carriers": set(), "strongest": set(), "seasonal": set()}

    def descriptor(_db: object, locator: SongIdentity) -> dict[str, object]:
        name = locator.normalized_path.removesuffix(".flac")
        titles: dict[str, tuple[str, str]] = state["titles"]  # type: ignore[assignment]
        title, artist = titles.get(name, (name, f"artist-{name}"))
        return {
            "title": title, "artist": artist, "album": "A", "album_artist": "", "duration_ms": None,
            "track_number": None, "disc_number": None, "year": None, "nomarr_file_key": name,
        }  # fmt: skip

    monkeypatch.setattr(wf, "descriptor_for_locator", descriptor)
    monkeypatch.setattr(
        wf, "songs_with_mood", lambda _db, _mood, *, strongest=False: state["strongest" if strongest else "carriers"]
    )
    monkeypatch.setattr(wf, "_seasonal_songs", lambda _db, _seasons: state["seasonal"])
    return state


def _names(results: list[dict[str, object]] | list) -> list[str]:
    return [str(r["nomarr_file_key"]) for r in results]


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("A mood mix returns songs that carry the requested mood")
def test_only_songs_carrying_the_mood_are_candidates_and_the_seed_need_not(library: dict[str, object]) -> None:
    index = _index({"seed": 0.0, "near": 0.1, "far": 1.0, "untagged_twin": 0.0})
    library["carriers"] = {_song("near"), _song("far")}  # the seed and 'untagged_twin' do not carry happy

    results = find_mood_mix(_song("seed"), "happy", 10, index, db=None)  # type: ignore[arg-type]

    assert _names(results) == ["near", "far"]


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("ranked by cosine similarity between the seed song's and each candidate's unit medoid")
def test_candidates_rank_by_cosine_to_the_seeds_medoid(library: dict[str, object]) -> None:
    index = _index({"seed": 0.0, "c": 1.2, "a": 0.2, "b": 0.7})
    library["carriers"] = {_song(n) for n in "abc"}

    results = find_mood_mix(_song("seed"), "happy", 10, index, db=None)  # type: ignore[arg-type]

    assert _names(results) == ["a", "b", "c"]
    assert [r["score"] for r in results] == pytest.approx([np.cos(0.2), np.cos(0.7), np.cos(1.2)], abs=1e-3)


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("library copies of the same normalized title-and-artist song appear once")
def test_the_seed_and_copies_of_it_are_excluded_and_other_copies_appear_once(library: dict[str, object]) -> None:
    index = _index({"seed": 0.0, "seed_copy": 0.01, "x1": 0.1, "x2": 0.2, "y": 0.3})
    library["titles"] = {
        "seed": ("Seed Song", "The Artist"),
        "seed_copy": ("Seed Song (Remastered)", "The Artist"),  # normalises to the seed's title + artist
        "x1": ("Other", "Someone"),
        "x2": ("Other", "Someone"),  # a library copy of x1
    }
    library["carriers"] = {_song(n) for n in ("seed", "seed_copy", "x1", "x2", "y")}  # the seed itself carries it too

    results = find_mood_mix(_song("seed"), "happy", 10, index, db=None)  # type: ignore[arg-type]

    assert _names(results) == ["x1", "y"]  # best-ranked copy kept; no seed, no seed copy


@pytest.mark.spec("20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused")
@pytest.mark.unit
@pytest.mark.proves('A mood mix for an unknown mood is refused (ValueError "Unknown mood"')
def test_an_unknown_mood_is_refused(library: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="Unknown mood"):
        find_mood_mix(_song("seed"), "gloomy", 5, _index({"seed": 0.0}), db=None)  # type: ignore[arg-type]


@pytest.mark.spec("20261221-073412-a-mood-mix-whose-seed-song-is-absent-from-the-mood-index-is-refused")
@pytest.mark.unit
@pytest.mark.proves("A seed song absent from the mood index is refused (MoodMixSeedError; 404 at the API).")
def test_a_seed_missing_from_the_index_is_refused(library: dict[str, object]) -> None:
    with pytest.raises(MoodMixSeedError):
        find_mood_mix(_song("new_song"), "happy", 5, _index({"seed": 0.0}), db=None)  # type: ignore[arg-type]


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("if that label is unavailable the mix is unavailable")
def test_a_mood_without_a_tag_label_cannot_be_gated(
    library: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wf, "songs_with_mood", lambda _db, _mood: None)

    with pytest.raises(MoodMixUnavailableError):
        find_mood_mix(_song("seed"), "happy", 5, _index({"seed": 0.0}), db=None)  # type: ignore[arg-type]


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves(
    "Results are re-ranked to spread artists with the shared artist-repeat rule, without dropping candidates"
)
def test_mood_mix_follows_the_artist_reranking(library: dict[str, object]) -> None:
    """Requirement: mood mixes follow the artist re-ranking (artist_rerank_comp)."""
    angles = {"seed": 0.0, **{f"big{i}": 0.01 * (i + 1) for i in range(7)}, "other": 0.5}
    index = _index(angles)
    library["titles"] = {f"big{i}": (f"Big song {i}", "Big") for i in range(7)}
    library["carriers"] = {_song(n) for n in angles if n != "seed"}

    results = find_mood_mix(_song("seed"), "happy", 6, index, db=None)  # type: ignore[arg-type]

    # count 6 -> step 1: Big's k-th song sits at 2k, so Other (rank 7) beats Big's 5th (8).
    assert _names(results) == [*(f"big{i}" for i in range(4)), "other", "big4"]


NOW = 1_000 * 86_400.0


def _tag_db(library: dict[str, object]) -> SimpleNamespace:
    """A db whose batch tag read answers title/artist from the library fixture's titles."""

    def tags(songs: list[SongIdentity], *, name_starts_with: str) -> dict[SongIdentity, tuple[SimpleNamespace, ...]]:
        titles: dict[str, tuple[str, str]] = library["titles"]  # type: ignore[assignment]
        out = {}
        for song in songs:
            name = song.normalized_path.removesuffix(".flac")
            title, artist = titles.get(name, (name, f"artist-{name}"))
            value = title if name_starts_with == "title" else artist
            out[song] = (SimpleNamespace(name=name_starts_with, value=value),)
        return out

    return SimpleNamespace(library=SimpleNamespace(list_song_tags_for_songs=tags))


def _played(name: str, *days_ago: float, playcount: int = 0) -> dict[str, object]:
    return {
        "track": {"title": name, "artist": f"artist-{name}"},
        "play_times": [NOW - d * 86_400.0 for d in days_ago],
        "playcount": playcount or len(days_ago),
    }


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("The seed is the weighted cosine medoid of those songs' mood vectors")
def test_history_seeds_the_mix_with_the_weighted_medoid_of_plays_carrying_the_mood(
    library: dict[str, object],
) -> None:
    """Requirement: the seed is the weighted medoid of recent plays of songs carrying the mood (mood_seed_comp)."""
    index = _index({"a": 0.0, "b": 0.1, "c": 1.0, "d": 0.05, "x": 0.1})
    library["carriers"] = {_song(n) for n in "abcd"}  # x does not carry the mood
    history = [_played("b", 0, 1), _played("c", 2), _played("x", 0, 0, 0, 0)]

    mix = find_mood_mix_from_history(history, "happy", 10, index, _tag_db(library), now=NOW)  # type: ignore[arg-type]

    assert mix["window_days"] == 7
    assert mix["seed"] is not None
    assert mix["seed"]["nomarr_file_key"] == "b"  # x's plays are ignored; b outweighs c
    assert _names(mix["songs"]) == ["d", "a", "c"]  # ranked by cosine to b; the seed itself left out


@pytest.mark.spec("20261221-061020-history-based-mood-mixes-pick-their-seed-from-the-user-s-weighted-recent")
@pytest.mark.unit
@pytest.mark.proves("the seed is chosen among indexed songs carrying the mood that the user has played")
def test_history_without_a_play_carrying_the_mood_has_no_seed(library: dict[str, object]) -> None:
    index = _index({"a": 0.0, "x": 0.1})
    library["carriers"] = {_song("a")}

    with pytest.raises(MoodMixNoHistoryError):
        find_mood_mix_from_history([_played("x", 0)], "happy", 10, index, _tag_db(library), now=NOW)  # type: ignore[arg-type]


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
@pytest.mark.proves("Mood mixes subtract those songs from the carrier set (and from history seeds).")
def test_confirmed_seasonal_songs_leave_a_mood_mix_unless_asked_for(library: dict[str, object]) -> None:
    index = _index({"seed": 0.0, "a": 0.1, "carol": 0.2, "b": 0.3})
    library["carriers"] = {_song(n) for n in ("a", "carol", "b")}
    library["seasonal"] = {_song("carol")}

    default = find_mood_mix(_song("seed"), "happy", 10, index, db=None, kept_out=("christmas",))  # type: ignore[arg-type]
    asked = find_mood_mix(_song("seed"), "happy", 10, index, db=None, kept_out=())  # type: ignore[arg-type]

    assert _names(default) == ["a", "b"]
    assert _names(asked) == ["a", "carol", "b"]


@pytest.mark.spec("20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood")
@pytest.mark.unit
@pytest.mark.proves(
    "a random draw from its strict tier first, then from the regular tier when the strict one does not fill the mix"
)
def test_without_a_seed_the_strongest_tier_comes_first_and_the_rest_only_fills_up(library: dict[str, object]) -> None:
    library["carriers"] = {_song(n) for n in "abcdef"}
    library["strongest"] = {_song(n) for n in "ab"}

    names = _names(find_strongest_mood_songs("happy", 5, db=None))  # type: ignore[arg-type]

    assert set(names[:2]) == {"a", "b"}
    assert len(names) == 5


@pytest.mark.spec("20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood")
@pytest.mark.unit
@pytest.mark.proves("so making the mix again gives other songs")
def test_without_a_seed_another_mix_draws_other_songs(library: dict[str, object]) -> None:
    library["carriers"] = library["strongest"] = {_song(str(n)) for n in range(200)}

    first, second = (find_strongest_mood_songs("happy", 20, db=None, rng=random.Random(n)) for n in (1, 2))  # type: ignore[arg-type]

    assert set(_names(first)) != set(_names(second))


@pytest.mark.spec("20261223-220639-a-mood-mix-without-a-seed-song-draws-at-random-from-the-songs-whose-mood")
@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
@pytest.mark.proves(
    "Library copies of one song appear once, artists are spread by the shared artist-repeat rule, and confirmed seasonal songs are left out unless the request includes them."
)
def test_without_a_seed_copies_appear_once_and_seasonal_songs_only_when_asked_for(library: dict[str, object]) -> None:
    library["titles"] = {"x1": ("Other", "Someone"), "x2": ("Other (Remastered)", "Someone")}
    library["carriers"] = library["strongest"] = {_song(n) for n in ("x1", "x2", "carol")}
    library["seasonal"] = {_song("carol")}

    default = _names(find_strongest_mood_songs("happy", 10, db=None, kept_out=("christmas",)))  # type: ignore[arg-type]
    asked = _names(find_strongest_mood_songs("happy", 10, db=None, kept_out=()))  # type: ignore[arg-type]

    assert len(default) == 1
    assert default[0] in ("x1", "x2")
    assert "carol" in asked


@pytest.mark.spec("20261221-073412-a-mood-mix-for-an-unknown-mood-is-refused")
@pytest.mark.unit
@pytest.mark.proves("A mood mix for an unknown mood is refused")
def test_without_a_seed_an_unknown_mood_is_refused(library: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="Unknown mood"):
        find_strongest_mood_songs("gloomy", 5, db=None)  # type: ignore[arg-type]
