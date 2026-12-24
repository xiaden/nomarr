"""Vibe vector writes and seed reads on real PostgreSQL: a write race, hot-tier seeds, and the current-vector check."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

import numpy as np
import pytest
from sqlalchemy import text
from sqlalchemy.orm import scoped_session, sessionmaker

from nomarr.helpers.dataclasses.vector_dataclass import BackboneInferenceWrite, BackboneVectorWrite
from nomarr.persistence.database.ml_inference_repo import MlInferenceRepo

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _unit(seed: int) -> tuple[float, ...]:
    vector = np.random.default_rng(seed).normal(size=512)
    return tuple(float(x) for x in vector / np.linalg.norm(vector))


def _command(seed: int, tag: str) -> BackboneVectorWrite:
    return BackboneVectorWrite(vector=_unit(seed), model_suite_hash=tag, num_segments=2, genres=("a",))


@pytest.mark.spec("20261224-111040-the-vibe-run-and-an-analysis-worker-can-store-the-same-song-s-vector-at-")
@pytest.mark.proves(
    "When both store the vibe vector of one song at the same time, both succeed and the later one stands."
)
def test_two_writers_of_the_same_songs_vibe_vector_both_succeed_and_the_later_one_stands(
    db, seed_data, pg_engine: Engine
) -> None:
    """The backfill's write meets the worker's write after both deleted: the loser replaces the row, not an error."""
    song = seed_data["song_identities"][0]
    sessions = scoped_session(sessionmaker(bind=pg_engine))
    repo = MlInferenceRepo(sessions)
    failures: list[BaseException] = []

    # Writer A (this thread) has deleted and inserted, and not yet committed.
    song_id = repo._resolve_song_id(song)
    repo._delete_vectors_for_song_backbone(song_id, "vibe")
    repo._insert_vector(song_id, "vibe", _command(2, "vibe:first"))

    def writer_b() -> None:
        try:
            repo.replace_song_analysis_results(
                song, output_streams=[], backbones=[_inference("vibe", _command(9, "vibe:second"))]
            )
        except BaseException as error:
            failures.append(error)
        finally:
            sessions.remove()

    thread = threading.Thread(target=writer_b)
    thread.start()
    time.sleep(1.0)  # B has deleted nothing (A's row is uncommitted) and is waiting on A at its insert
    sessions.commit()
    thread.join(timeout=30)
    sessions.remove()
    try:
        assert not failures
        with pg_engine.connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT e.model_id, e.tier, e.embed_dim, e.num_segments FROM embeddings e "
                    "JOIN songs s ON s.id = e.song_id WHERE s.normalized_path = :path AND e.backbone_id = 'vibe'"
                ),
                {"path": song.normalized_path},
            ).all()
        assert [tuple(row) for row in rows] == [("vibe:second", "hot", 512, 2)]
    finally:
        with pg_engine.begin() as connection:
            connection.execute(text("DELETE FROM embeddings WHERE backbone_id = 'vibe'"))


def _inference(backbone: str, command: BackboneVectorWrite) -> BackboneInferenceWrite:
    return BackboneInferenceWrite(backbone=backbone, vectors=(command,), embedding_stream=None)


@pytest.mark.spec("20261224-111040-a-song-that-is-analysed-but-not-yet-indexed-can-start-a-path-or-a-mix")
@pytest.mark.proves(
    "A song whose vector is stored but not yet moved to the search index can be used in a song path or song alchemy."
)
def test_a_song_with_only_a_hot_vector_is_found_as_a_seed_but_not_by_the_cold_only_read(
    db, seed_data, pg_engine
) -> None:
    """A song analysed since the last promotion has a hot row: the seed read finds it, the default read does not."""
    song = seed_data["song_identities"][0]
    db.ml.replace_song_backbone_vector(song, "vibe", _command(3, "vibe:t"))
    try:
        assert db.ml.get_song_vector("vibe", song) is None
        seed = db.ml.get_song_vector("vibe", song, include_hot=True)
        assert seed is not None
        assert seed.vector == pytest.approx(_unit(3), abs=1e-2)
        db.ml.index_backbone_embeddings("vibe")
        cold = db.ml.get_song_vector("vibe", song)
        assert cold is not None
        assert db.ml.get_song_vector("vibe", song, include_hot=True) == cold  # the same form after promotion
    finally:
        with pg_engine.begin() as connection:
            connection.execute(text("DELETE FROM embeddings WHERE backbone_id = 'vibe'"))


@pytest.mark.spec("20261224-111040-a-vibe-vector-counts-only-if-the-installed-model-made-it")
@pytest.mark.proves("A song's vibe vector is current only if the installed vibe model made it;")
def test_a_current_vibe_vector_is_one_of_the_installed_model_in_either_tier(db, seed_data, pg_engine) -> None:
    """The re-analysis check: the installed model's tag, hot or cold; another model's vector or none is not current."""
    song, other = seed_data["song_identities"][0], seed_data["song_identities"][1]
    try:
        assert not db.ml.has_song_vector("vibe", song, "vibe:t")
        db.ml.replace_song_backbone_vector(song, "vibe", _command(3, "vibe:t"))
        assert db.ml.has_song_vector("vibe", song, "vibe:t")
        assert not db.ml.has_song_vector("vibe", song, "vibe:newer")
        assert not db.ml.has_song_vector("vibe", other, "vibe:t")
        db.ml.index_backbone_embeddings("vibe")
        assert db.ml.has_song_vector("vibe", song, "vibe:t")
    finally:
        with pg_engine.begin() as connection:
            connection.execute(text("DELETE FROM embeddings WHERE backbone_id = 'vibe'"))
