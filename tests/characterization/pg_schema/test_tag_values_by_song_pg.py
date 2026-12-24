"""Tag values by song, and the signature that says whether they changed.

The library map reads one tag of every song, which must stay inside the 30 s statement limit.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_tag_dataclass import CalibrationMoodMarker, MoodAssignments, SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

_NAMES = ("nom:mood-strict", "nom:mood-loose")


@pytest.mark.spec("20261223-055500-map-colours-follow-the-genre-family-list-setting-and-the-strongest-mood-")
@pytest.mark.proves("a song has the colour of the first of its genres that belongs to a configured family")
def test_a_song_s_values_keep_the_order_of_its_file(db, seed_data) -> None:
    """The first genre of a file that belongs to a family decides the song's colour."""
    song = seed_data["song_identities"][0]
    genres = ("Zydeco", "Rock", "Ambient")
    db.library.replace_song_tags(song, [SongTagAssignment(name="genre", value=g, source="file") for g in genres])
    assert tuple(db.library.list_tag_values_by_song(("genre",))[song]["genre"]) == genres


@pytest.mark.spec("20261222-024154-a-cache-a-feature-needs-is-kept-current-by-nomarr-itself-and-can-be-rebu")
@pytest.mark.proves(
    "Nomarr builds that cache itself when it is missing, outdated or out of date with the data it was built from"
)
def test_the_signature_changes_when_a_song_s_value_does(db, seed_data) -> None:
    song = seed_data["song_identities"][0]

    def signature_with(mood: str) -> tuple[int, int]:
        moods = MoodAssignments(strict=(mood,))
        db.library.tags.replace_mood_tags(song, moods, CalibrationMoodMarker.uncalibrated())
        return tuple(db.library.tag_values_by_song_signature(_NAMES, namespace="nom"))

    happy = signature_with("happy")
    assert signature_with("calm") != happy
    assert signature_with("happy") == happy
