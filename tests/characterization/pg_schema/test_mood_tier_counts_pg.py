"""Per-tier mood counts count songs, not tag rows summed across tiers.

Spec: 20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n. Tiers are
inclusive, so a strict song is in all three, and adding the strict, regular and loose counts together gives
more songs than the library has. ``get_mood_tier_counts_with_result`` returns each tier's own song count,
which can never exceed the number of songs.
"""

from __future__ import annotations

import pytest

from nomarr.components.analytics.analytics_comp import compute_mood_tier_counts
from nomarr.components.analytics.mood_analysis_comp import get_mood_value_counts
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput
from nomarr.helpers.dataclasses.song_tag_dataclass import CalibrationMoodMarker, MoodAssignments

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.fixture
def three_songs(db):
    for lib in db.library.list_libraries():
        db.library.remove_library(lib)
    lib = db.library.create_library(Library(name="tiers", root_path="/music/tiers"))
    identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    songs = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path=f"{lib.root_path}/{name}",
                scan=SongScanUpdate(normalized_path=name, file_size=1, modified_time=1, duration_seconds=1.0),
            )
            for name in ("a.flac", "b.flac", "c.flac")
        ]
    )
    # Tiers are inclusive: a strict mood is also regular and loose.
    moods = (
        MoodAssignments(strict=("Happy",), regular=("Happy",), loose=("Happy",)),
        MoodAssignments(regular=("Happy",), loose=("Happy",)),
        MoodAssignments(loose=("Happy", "Calm")),
    )
    for song, assignments in zip(songs, moods, strict=True):
        db.library.tags.replace_mood_tags(song, assignments, CalibrationMoodMarker.uncalibrated())
    yield songs
    for existing in db.library.list_libraries():
        db.library.remove_library(existing)


@pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
@pytest.mark.proves("counts songs (not assignments) per mood in each tier (strict, regular, loose)")
def test_each_tier_counts_its_own_songs(db, three_songs) -> None:
    items = {item.mood: item for item in compute_mood_tier_counts(get_mood_value_counts(db))}

    assert (items["Happy"].strict, items["Happy"].regular, items["Happy"].loose) == (1, 2, 3)
    assert (items["Calm"].strict, items["Calm"].regular, items["Calm"].loose) == (0, 0, 1)
    assert max(item.loose for item in items.values()) <= len(three_songs)
