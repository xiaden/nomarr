"""The library map facade: colours from the family list and mood tiers, details only for the revision drawn."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import numpy as np
import pytest

from nomarr.facades.library_map import LibraryMapFacade, MapRevisionError, token_of
from nomarr.helpers.constants.library_map import (
    COLOUR_CHECK_SECONDS,
    LIBRARY_MAP_DETAILS_MAX,
    MAP_MOODS,
    NO_MOOD_CODE,
    OTHER_FAMILY,
)
from nomarr.helpers.dataclasses.library_map_dataclass import MapPlaces, MapSnapshot
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.song_locator_codec import decode_song_locator

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
SONGS = tuple(SongIdentity(library=LIB, normalized_path=f"{name}.flac") for name in ("a", "b", "c", "d"))
FAMILIES = "Metal: metal | Jazz: jazz, swing | Pop: pop"


def _facade(*, snapshot: MapSnapshot | None, genres=None, moods=None, tags=None) -> LibraryMapFacade:
    db, maps, config = MagicMock(), MagicMock(), MagicMock()
    maps.default_backbone = "effnet"
    maps.snapshot.return_value = snapshot
    maps.status.return_value = {"build": {"running": False, "gave_up": False, "error": None}}
    config.get.return_value = FAMILIES

    def values(names, namespace="default"):
        return (moods if namespace == "nom" else genres) or {}

    db.library.list_tag_values_by_song.side_effect = values
    db.library.list_song_tags_for_songs.return_value = tags or {}
    return LibraryMapFacade(db, maps, config)


def _snapshot(revision: int = 3) -> MapSnapshot:
    places = MapPlaces(
        plane=np.linspace(0, 1, 8, dtype=np.float32).reshape(4, 2),
        space=np.linspace(0, 1, 12, dtype=np.float32).reshape(4, 3),
    )
    return MapSnapshot(revision=revision, songs=SONGS, places=places)


@pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-")
@pytest.mark.unit
@pytest.mark.proves("the family of the first of its genre tags (in the order the file lists them) that joins a family")
def test_a_song_takes_the_family_of_its_first_genre_in_the_list_and_others_are_other() -> None:
    facade = _facade(
        snapshot=_snapshot(),
        genres={
            SONGS[0]: {"genre": ("Death Metal", "Jazz")},
            SONGS[1]: {"genre": ("Smooth Jazz",)},
            SONGS[2]: {"genre": ("Throat Singing",)},
        },  # SONGS[3] has no genre at all
    )

    _, colours = facade.genre_colours()

    assert colours.families == ("Metal", "Jazz", "Pop", OTHER_FAMILY)
    assert colours.codes.tolist() == [0, 1, 3, 3]  # song a: Metal, its first genre, wins over its later Jazz
    assert colours.counts == (1, 1, 0, 2)


@pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-")
@pytest.mark.unit
@pytest.mark.proves("Colour by mood gives each song the strongest tier it carries for the chosen mood")
def test_a_mood_colours_each_song_by_the_strongest_tier_it_carries() -> None:
    facade = _facade(
        snapshot=_snapshot(),
        moods={
            SONGS[0]: {"nom:mood-strict": ("Happy",), "nom:mood-regular": ("Happy",), "nom:mood-loose": ("Happy",)},
            SONGS[1]: {"nom:mood-regular": ("Happy", "Calm"), "nom:mood-loose": ("Happy", "Calm")},
            SONGS[2]: {"nom:mood-loose": ("Happy",)},
        },
    )

    _, happy = facade.mood_colours("Happy")

    assert happy.tiers.tolist() == [3, 2, 1, 0]
    assert happy.carriers == 3
    assert facade.moods() == [("Happy", 3), ("Calm", 1)]  # most common first
    with pytest.raises(ValueError, match="No song carries"):
        facade.mood_colours("Furious")


@pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-")
@pytest.mark.unit
@pytest.mark.proves("the one in which its score ranks highest in the library, not the one with the highest score")
def test_a_song_s_strongest_mood_is_the_one_it_ranks_highest_in_not_the_highest_score() -> None:
    happy, sad = (f"nom:{label}_musicnn_{model}" for label, model in MAP_MOODS if label in {"Happy", "Sad"})
    facade = _facade(
        snapshot=_snapshot(),
        moods={
            # Happy scores run high for every song: song b's 0.90 is the lowest of them, its Sad 0.20 the highest.
            SONGS[0]: {happy: ("0.99",), sad: ("0.01",)},
            SONGS[1]: {happy: ("0.90",), sad: ("0.20",)},
            SONGS[2]: {happy: ("0.95",), sad: ("0.10",)},
        },  # SONGS[3] was never scored
    )

    token, colours = facade.strongest_mood_colours()

    assert token == token_of(_snapshot())
    names = [colours.moods[code] if code != NO_MOOD_CODE else None for code in colours.codes]
    assert (names[0], names[1], names[3]) == ("Happy", "Sad", None)
    assert dict(zip(colours.moods, colours.counts, strict=True))["Aggressive"] == 0
    assert sum(colours.counts) == 3
    assert colours.strength[2] < colours.strength[0]  # song c is in the middle of both
    assert colours.strength[3] == 0


@pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-")
@pytest.mark.unit
@pytest.mark.proves("changed tags are looked for in the background, at most once a minute, and show on a later request")
def test_a_changed_mood_tag_changes_the_colours_without_a_request_waiting_for_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The colours at hand are served while the tags are looked at in the background, once a minute at most."""
    clock = SimpleNamespace(value=1000.0)
    monkeypatch.setattr("nomarr.facades.library_map.internal_s", lambda: clock)
    started: list[tuple[Any, tuple[Any, ...]]] = []
    monkeypatch.setattr(
        "nomarr.facades.library_map.threading.Thread",
        lambda target, args, **_kw: SimpleNamespace(start=lambda: started.append((target, args))),
    )
    moods = {SONGS[0]: {"nom:mood-loose": ("Happy",)}}
    facade = _facade(snapshot=_snapshot(), moods=moods)
    stored = {"nom": (1, 11), "default": (0, 0)}
    signature = facade._db.library.tag_values_by_song_signature
    signature.side_effect = lambda _names, namespace="default": stored[namespace]
    assert facade.mood_colours("Happy")[1].tiers.tolist() == [1, 0, 0, 0]
    looks = signature.call_count

    moods[SONGS[0]] = {"nom:mood-strict": ("Happy",)}
    stored["nom"] = (1, 12)
    assert facade.mood_colours("Happy")[1].tiers.tolist() == [1, 0, 0, 0]
    assert not started  # looked a moment ago

    clock.value += COLOUR_CHECK_SECONDS
    assert facade.mood_colours("Happy")[1].tiers.tolist() == [1, 0, 0, 0]
    facade.mood_colours("Happy")
    assert len(started) == 1  # one look at a time
    assert signature.call_count == looks  # no request looked itself

    target, args = started[0]
    target(*args)
    assert facade.mood_colours("Happy")[1].tiers.tolist() == [3, 0, 0, 0]


@pytest.mark.spec("20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click")
@pytest.mark.unit
@pytest.mark.proves(
    "a details request names point indices and the revision it was drawn from and returns the title, artist, album and locator of each, and a revision that no longer matches is refused with 409 so the client reloads the points."
)
def test_details_are_given_only_for_the_revision_that_was_drawn() -> None:
    snapshot = _snapshot()
    tags = {
        SONGS[1]: (
            SongTagAssignment(name="title", value="Blue in Green"),
            SongTagAssignment(name="artist", value="Miles Davis"),
        )
    }
    facade = _facade(snapshot=snapshot, tags=tags)

    songs = facade.songs(token_of(snapshot), [1])

    assert (songs[0].title, songs[0].artist, songs[0].album) == ("Blue in Green", "Miles Davis", "")
    assert decode_song_locator(songs[0].file_id).path == "b.flac"
    with pytest.raises(MapRevisionError):
        facade.songs("2-4", [1])  # drawn under an earlier revision
    with pytest.raises(MapRevisionError):
        facade.songs("3-5", [1])  # the set of points changed since


@pytest.mark.spec("20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click")
@pytest.mark.unit
@pytest.mark.proves("At most LIBRARY_MAP_DETAILS_MAX indices are accepted per request.")
def test_details_refuse_too_many_points_and_points_outside_the_map() -> None:
    snapshot = _snapshot()
    facade = _facade(snapshot=snapshot)

    with pytest.raises(ValueError, match="At most"):
        facade.songs(token_of(snapshot), list(range(LIBRARY_MAP_DETAILS_MAX + 1)))
    for bad in (-1, 4):
        with pytest.raises(ValueError, match="outside"):
            facade.songs(token_of(snapshot), [bad])


@pytest.mark.spec("20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click")
@pytest.mark.unit
@pytest.mark.proves("The places in space are a response of their own, with three such columns in the same order.")
def test_points_carry_one_coordinate_pair_per_song_under_a_token() -> None:
    snapshot = _snapshot(revision=7)
    facade = _facade(snapshot=snapshot)

    points = facade.points()

    assert points.token == "7-4"
    assert len(points.x) == len(points.y) == 4
    space = facade.space()
    assert (space.token, space.places.shape) == ("7-4", (4, 3))  # the same songs in the same order


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.proves("With nothing to build from, nothing starts.")
def test_a_build_asked_for_a_backbone_with_no_vectors_is_refused_and_starts_nothing() -> None:
    facade = _facade(snapshot=_snapshot())
    facade._db.ml.list_vector_collection_names.return_value = ["effnet"]  # type: ignore[attr-defined]

    with pytest.raises(ValueError, match="nothing to map"):
        facade.rebuild("no-such-backbone", "umap", {})
    facade._maps.start_build.assert_not_called()  # type: ignore[attr-defined]
