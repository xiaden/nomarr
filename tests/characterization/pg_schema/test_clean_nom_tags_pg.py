"""Cleaning nom tags removes only what Nomarr did not generate and queues a file rewrite."""

from __future__ import annotations

import pytest

from nomarr.helpers.constants.file_states import STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    CalibrationMoodMarker,
    HeadScore,
    MoodAssignments,
    SongTagAssignment,
    is_nomarr_owned_tag,
)

_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate")
@pytest.mark.proves(
    "the mood tiers and head scores are kept; anything else, such as keys left by older versions, is dropped"
)
def test_clean_keeps_mood_tiers_and_head_scores_drops_imported_nom_tags_and_queues_rewrite(db, seed_data) -> None:
    """See the record this names."""
    song = seed_data["song_identities"][0]
    db.library.replace_song_tags(
        song,
        [
            SongTagAssignment(name="nom:source", value="flac", namespace="nom", source="nomarr"),
            SongTagAssignment(name="isrc", value="USXXX0000001", namespace="default", source="nomarr"),
            SongTagAssignment(name="nom:dark_legacy", value="0.4", namespace="nom", source="nomarr"),
            SongTagAssignment(name="artist", value="Someone", namespace="default", source="nomarr"),
        ],
    )
    db.library.tags.replace_mood_tags(
        song, MoodAssignments(strict=("Happy",)), CalibrationMoodMarker.uncalibrated(), (HeadScore(_HAPPY, "0.8"),)
    )
    repo = db._song_state_repo
    song_id = db._vector_repo._resolve_song_storage_id(song)
    repo.remove_state_for_songs([song_id], STATE_TAGS_NOT_FRESH)
    repo.assign_state(song_id, STATE_TAGS_CURRENT)

    assert db.library.count_unowned_namespace_tags("nom", is_nomarr_owned_tag) == (2, 1)
    result = db.library.remove_unowned_namespace_tags("nom", is_nomarr_owned_tag)

    assert (result.removed_song_tags, result.changed_songs) == (2, 1)
    assert result.removed_tags >= 2
    remaining = {(t.namespace, t.name) for t in db.library.list_tags_for_song(song)}
    assert remaining == {("nom", "nom:mood-strict"), ("nom", _HAPPY), ("default", "artist"), ("default", "isrc")}
    states = db._song_state_repo.get_song_states(song_id)
    assert STATE_TAGS_NOT_FRESH in states
    assert STATE_TAGS_CURRENT not in states
