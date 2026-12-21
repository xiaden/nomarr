"""Cleaning nom tags removes only what Nomarr did not generate and queues a file rewrite."""

from __future__ import annotations

import pytest

from nomarr.helpers.constants.file_states import STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH
from nomarr.helpers.dataclasses.song_tag_dataclass import NOMARR_GENERATED_TAG_NAMES, SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261221-073411-cleaning-nomarr-namespace-tags-removes-only-tags-nomarr-did-not-generate")
def test_clean_keeps_mood_tiers_drops_imported_nom_tags_and_queues_rewrite(db, seed_data) -> None:
    """See the record this names."""
    song = seed_data["song_identities"][0]
    db.library.replace_song_tags(
        song,
        [
            SongTagAssignment(name="nom:mood-strict", value="Happy", namespace="nom", source="nomarr"),
            SongTagAssignment(name="nom:isrc", value="USXXX0000001", namespace="nom", source="nomarr"),
            SongTagAssignment(name="nom:dark_essentia21_legacy", value="0.4", namespace="nom", source="nomarr"),
            SongTagAssignment(name="artist", value="Someone", namespace="default", source="nomarr"),
        ],
    )
    repo = db._song_state_repo
    song_id = db._vector_repo._resolve_song_storage_id(song)
    repo.remove_state_for_songs([song_id], STATE_TAGS_NOT_FRESH)
    repo.assign_state(song_id, STATE_TAGS_CURRENT)

    assert db.library.count_unowned_namespace_tags("nom", NOMARR_GENERATED_TAG_NAMES) == (2, 1)
    result = db.library.remove_unowned_namespace_tags("nom", NOMARR_GENERATED_TAG_NAMES)

    assert (result.assignments_removed, result.songs_affected) == (2, 1)
    assert result.tags_removed >= 2
    remaining = {(t.namespace, t.name) for t in db.library.list_tags_for_song(song)}
    assert remaining == {("nom", "nom:mood-strict"), ("default", "artist")}
    states = db._song_state_repo.get_song_states(song_id)
    assert STATE_TAGS_NOT_FRESH in states
    assert STATE_TAGS_CURRENT not in states
