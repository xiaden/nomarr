"""Tag values by song, and the signature that says whether they changed.

The library map reads one tag of every song, which must stay inside the 30 s statement limit.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import CalibrationMoodMarker, MoodAssignments, SongTagAssignment

pytestmark = [
    pytest.mark.requires_database,
    pytest.mark.characterization,
    pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-"),
]

_NAMES = ("nom:mood-strict", "nom:mood-loose")


def test_every_song_gets_its_values_of_the_named_tags(db, seed_data) -> None:
    first, _, other_library = seed_data["song_identities"][:3]
    moods = MoodAssignments(strict=("happy", "calm"), loose=("sad",))
    db.library.tags.replace_mood_tags(first, moods, CalibrationMoodMarker.uncalibrated())
    db.library.tags.replace_mood_tags(
        other_library, MoodAssignments(strict=("sad",)), CalibrationMoodMarker.uncalibrated()
    )
    values = db.library.list_tag_values_by_song(_NAMES, namespace="nom")
    assert set(values[first]) == set(_NAMES)
    assert set(values[first]["nom:mood-strict"]) == {"happy", "calm"}
    assert tuple(values[first]["nom:mood-loose"]) == ("sad",)
    assert tuple(values[other_library]["nom:mood-strict"]) == ("sad",)

    rows = sum(len(found) for song in values.values() for found in song.values())
    assert db.library.tag_values_by_song_signature(_NAMES, namespace="nom")[0] == rows


def test_a_song_s_values_keep_the_order_of_its_file(db, seed_data) -> None:
    """The first genre of a file that belongs to a family decides the song's colour."""
    song = seed_data["song_identities"][0]
    genres = ("Zydeco", "Rock", "Ambient")
    db.library.replace_song_tags(song, [SongTagAssignment(name="genre", value=g, source="file") for g in genres])
    assert tuple(db.library.list_tag_values_by_song(("genre",))[song]["genre"]) == genres


def test_tags_that_do_not_exist_give_nothing(db, seed_data) -> None:
    assert db.library.list_tag_values_by_song(("no-such-tag",)) == {}
    assert db.library.list_tag_values_by_song(_NAMES, namespace="elsewhere") == {}
    assert tuple(db.library.tag_values_by_song_signature(("no-such-tag",))) == (0, 0)


def test_the_signature_changes_when_a_song_s_value_does(db, seed_data) -> None:
    song = seed_data["song_identities"][0]

    def signature_with(mood: str) -> tuple[int, int]:
        moods = MoodAssignments(strict=(mood,))
        db.library.tags.replace_mood_tags(song, moods, CalibrationMoodMarker.uncalibrated())
        return tuple(db.library.tag_values_by_song_signature(_NAMES, namespace="nom"))

    happy = signature_with("happy")
    assert signature_with("calm") != happy
    assert signature_with("happy") == happy
