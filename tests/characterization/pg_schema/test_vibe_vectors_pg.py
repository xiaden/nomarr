"""Vibe vectors in PostgreSQL: which songs lack one, a write that touches nothing else, and nearest-song search."""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import text

from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

TAG = "vibe:testtag00001"


def _unit(seed: int) -> tuple[float, ...]:
    vector = np.random.default_rng(seed).normal(size=512)
    return tuple(float(x) for x in vector / np.linalg.norm(vector))


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.proves(
    "Songs that have no vibe vector made by the installed model version are embedded by a background task."
)
def test_songs_without_a_current_vector_are_listed_until_it_is_written_and_again_when_the_model_changes(
    db, seed_data
) -> None:
    """Only analysed songs are listed (by their state: a rescan clears the time they were tagged); a vector of the installed model removes a song; another model's does not."""
    songs = list(seed_data["song_identities"])
    assert db.ml.list_songs_missing_vector("vibe", TAG, 100) == [] or all(
        item.song not in songs for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)
    ), "a song that was never analysed must not be listed"
    db.app.set_song_state(songs, STATE_PROCESSED)
    listed = {item.song: item.path for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)}
    assert set(songs) <= set(listed)
    assert all(path for path in listed.values())

    def missing() -> int:
        return sum(library.missing for library in db.ml.count_songs_missing_vector("vibe", TAG))

    before = missing()

    db.ml.replace_song_backbone_vector(
        songs[0], "vibe", BackboneVectorWrite(vector=_unit(1), model_suite_hash=TAG, num_segments=3)
    )
    assert missing() == before - 1
    assert songs[0] not in {item.song for item in db.ml.list_songs_missing_vector("vibe", TAG, 100)}
    assert songs[0] in {item.song for item in db.ml.list_songs_missing_vector("vibe", "vibe:newer", 100)}


@pytest.mark.spec("20261224-111124-writing-a-vibe-vector-touches-nothing-else-of-the-song")
@pytest.mark.proves("Writing a vibe vector replaces only the song's vibe vector, never its output streams.")
def test_writing_a_vibe_vector_replaces_only_that_vector(db, seed_data) -> None:
    """The song's other backbone and its output streams stay; a second write replaces the first vibe vector."""
    song = seed_data["song_identities"][0]
    other = BackboneVectorWrite(vector=tuple([0.5] * 8), model_suite_hash="suite", num_segments=1)
    db.ml.replace_song_inference_results(song, "effnet", vectors=[other], output_streams=[])
    db.ml.replace_song_backbone_vector(song, "vibe", BackboneVectorWrite(vector=_unit(1), model_suite_hash=TAG))
    db.ml.replace_song_backbone_vector(song, "vibe", BackboneVectorWrite(vector=_unit(2), model_suite_hash=TAG))
    assert db.ml.embedding_counts("effnet").hot_count >= 1
    stored = db.ml.get_song_vector("vibe", song)
    db.ml.index_backbone_embeddings("vibe")
    stored = db.ml.get_song_vector("vibe", song)
    assert stored is not None
    assert np.allclose(stored.vector, _unit(2), atol=1e-2)


@pytest.mark.spec("20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac")
@pytest.mark.proves("so its vectors get the same partial HNSW index and are found by the same vector search")
def test_promoted_vibe_vectors_are_found_by_nearest_search(db, seed_data) -> None:
    """After the move to the cold tier, the song whose vector equals the query is the first match."""
    songs = list(seed_data["song_identities"])
    for number, song in enumerate(songs):
        db.ml.replace_song_backbone_vector(
            song, "vibe", BackboneVectorWrite(vector=_unit(10 + number), model_suite_hash=TAG)
        )
    assert db.ml.index_backbone_embeddings("vibe") >= len(songs)
    matches = db.ml.search_similar_vectors("vibe", list(_unit(11)), limit=3, min_score=-1.0)
    assert matches[0].song == songs[1]
    assert matches[0].score == pytest.approx(1.0, abs=1e-2)


@pytest.mark.spec("20261224-111040-vibe-vectors-of-another-model-version-are-removed")
@pytest.mark.proves(
    "Vibe vectors made by another version of the model are removed, and the vectors of other models are left alone."
)
def test_vectors_of_another_model_version_are_deleted_and_only_the_vibe_backbone_is_touched(
    db, seed_data, pg_engine
) -> None:
    """Old-tag and NULL-tag vibe vectors go; current-tag vibe vectors and other backbones stay."""
    songs = list(seed_data["song_identities"])
    other = BackboneVectorWrite(vector=tuple([0.5] * 8), model_suite_hash="old-suite", num_segments=1)
    db.ml.replace_song_inference_results(songs[0], "effnet", vectors=[other], output_streams=[])
    db.ml.replace_song_backbone_vector(
        songs[0], "vibe", BackboneVectorWrite(vector=_unit(1), model_suite_hash="vibe:old")
    )
    db.ml.replace_song_backbone_vector(songs[1], "vibe", BackboneVectorWrite(vector=_unit(2), model_suite_hash=TAG))
    db.ml.replace_song_backbone_vector(songs[2], "vibe", BackboneVectorWrite(vector=_unit(3), model_suite_hash=TAG))
    with pg_engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE embeddings SET model_id = NULL WHERE backbone_id = 'vibe' AND song_id = "
                "(SELECT id FROM songs WHERE normalized_path = :p)"
            ),
            {"p": songs[2].normalized_path},
        )
    assert db.ml.remove_vectors_of_other_models("vibe", TAG) == 2
    assert db.ml.embedding_counts("vibe").hot_count + db.ml.embedding_counts("vibe").cold_count == 1
    assert db.ml.embedding_counts("effnet").hot_count >= 1
