"""One song's ML write: what it stores, and how many statements it takes.

A worker's write for one song inserted every head's output streams twice (once per backbone call, each
replacing all of the song's streams) and resolved the same song again for every step. The write must store
exactly what the old sequence stored, in far fewer statements.
"""

from __future__ import annotations

import collections
import re
from typing import Any

import numpy as np
import pytest
from sqlalchemy import event, text

from nomarr.components.ml.inference.ml_embedding_stream_comp import build_embedding_stream
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity
from nomarr.helpers.dto.processing_dto import (
    DeferredBackboneVectorWrite,
    DeferredFileWrites,
    DeferredOutputStreamWrite,
)

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

WORKER = "worker:tag:0"


def _writes(song: Any, seed: int) -> DeferredFileWrites:
    """A realistic song: 3 tag keys + version, 24 head streams, 2 backbones."""
    rng = np.random.default_rng(seed)
    backbones = []
    for backbone, dim in (("effnet", 1280), ("musicnn", 200)):
        patches = rng.normal(size=(40, dim)).astype(np.float32)
        stream = build_embedding_stream(backbone, patches, rng.normal(scale=0.1, size=16000 * 70).astype(np.float32))
        vector = BackboneVectorWrite(
            vector=tuple(float(x) for x in patches.mean(axis=0)), model_suite_hash="suite", num_segments=40
        )
        backbones.append(DeferredBackboneVectorWrite(backbone=backbone, vectors=[vector], embedding_stream=stream))
    streams = [
        DeferredOutputStreamWrite(
            output_id=f"head{i // 2}:{i % 2}", values=[float(v) for v in rng.random(40)], output_index=i % 2
        )
        for i in range(24)
    ]
    return DeferredFileWrites(
        song=song,
        path=f"/tmp/{seed}.flac",
        db_tags={"mood-loose": ["Party-like", "Fringe"], "mood-regular": ["Fringe"], "nom_version": "abc123"},
        namespace="nom",
        tagger_version="abc123",
        chromaprint=f"fingerprint-{seed}",
        raw_output_streams=streams,
        backbone_vectors=backbones,
    )


def _claim(db, song) -> None:
    assert db.app.add_claim(
        WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id=WORKER, claim_type=None), claimed_at_ms=1)
    )


def _snapshot(db, song) -> dict[str, Any]:
    """Everything the write stores for *song*, without ids or timestamps."""
    with db._pg_engine.connect() as conn:
        song_id = conn.execute(
            text("select s.id from songs s join libraries l on l.id = s.library_id "
                 "where l.library_uuid = :u and s.normalized_path = :p"),
            {"u": song.library.library_uuid, "p": song.normalized_path},
        ).scalar_one()  # fmt: skip
        q = lambda sql: [tuple(r) for r in conn.execute(text(sql), {"s": song_id}).all()]  # noqa: E731
        return {
            "tags": sorted(
                q(
                    "select t.namespace, t.name, t.value, st.source from song_tags st "
                    "join tags t on t.id = st.tag_id where st.song_id = :s"
                )
            ),
            "chromaprint": q("select chromaprint from songs where id = :s"),
            "tagged": q("select last_tagged_at is not null from songs where id = :s"),
            "streams": sorted(
                q("select output_id, output_index, values::text from ml_output_streams where song_id = :s")
            ),
            "vectors": sorted(
                q(
                    "select backbone_id, model_id, embed_dim, num_segments, embedding::text from embeddings where song_id = :s"
                )
            ),
            "embedding_streams": sorted(
                q(
                    "select backbone_id, n_patches, embed_dim, patch_seconds, hop_seconds, md5(embeddings), "
                    "md5(loudness_db) from ml_embedding_streams where song_id = :s"
                )
            ),
            "states": sorted(
                q(
                    "select ss.name from song_state_assignments a join song_states ss "
                    "on ss.id = a.state_id where a.song_id = :s"
                )
            ),
            "claims": q("select count(*) from worker_claims where value->>'file_id' = (:s)::text"),
        }


def _counted(db, fn) -> collections.Counter[str]:
    counts: collections.Counter[str] = collections.Counter()

    def count(_conn, _cursor, statement, _params, _context, executemany) -> None:
        first = re.sub(r"\s+", " ", statement.strip()).split(" ")
        kind = first[0].upper()
        if kind in ("INSERT", "DELETE") and len(first) > 2:
            kind = f"{kind} {first[2]}"
        elif kind == "UPDATE" and len(first) > 1:
            kind = f"UPDATE {first[1]}"
        elif kind == "SELECT":
            match = re.search(r"(?i)\sFROM\s+(\S+)", statement)
            kind = f"SELECT {match.group(1) if match else ''}"
        counts[kind] += 1

    event.listen(db._pg_engine, "before_cursor_execute", count)
    try:
        fn()
    finally:
        event.remove(db._pg_engine, "before_cursor_execute", count)
    return counts


def _old_write(db, writes: DeferredFileWrites, worker_id: str) -> None:
    """The write sequence as it was before (success path, verbatim): the oracle."""
    from nomarr.components.library.library_song_mutation_comp import set_chromaprint, update_last_tagged_at
    from nomarr.components.library.library_song_state_comp import transition_song_state
    from nomarr.components.library.song_sync_comp import save_song_tags
    from nomarr.components.tagging.tag_parsing_comp import parse_tag_values
    from nomarr.components.workers.worker_discovery_comp import release_claim
    from nomarr.helpers.constants.file_states import (
        STATE_NOT_PROCESSED,
        STATE_NOT_VECTORS_EXTRACTED,
        STATE_PROCESSED,
        STATE_VECTORS_EXTRACTED,
    )
    from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStreamWrite

    parsed = parse_tag_values(writes.db_tags) if writes.db_tags else {}
    save_song_tags(db, writes.song, {(n if n.startswith("nom:") else f"nom:{n}"): v for n, v in parsed.items()})
    if writes.chromaprint:
        set_chromaprint(db, writes.song, writes.chromaprint)
    stream_writes = [
        OutputStreamWrite(output_id=s.output_id, values=s.values, output_index=s.output_index)
        for s in writes.raw_output_streams
    ]
    for part in writes.backbone_vectors:
        db.ml.replace_song_inference_results(
            song=writes.song,
            backbone=part.backbone,
            vectors=part.vectors,
            output_streams=stream_writes,
            embedding_stream=part.embedding_stream,
        )
    transition_song_state(db, [writes.song], STATE_NOT_PROCESSED, STATE_PROCESSED)
    update_last_tagged_at(db, writes.song)
    transition_song_state(db, [writes.song], STATE_NOT_VECTORS_EXTRACTED, STATE_VECTORS_EXTRACTED)
    release_claim(db, writes.song, worker_id)


def test_a_song_write_stores_exactly_what_the_old_sequence_stored(db, seed_data) -> None:
    from nomarr.services.workers.discovery_worker import _execute_deferred_writes

    old_song, new_song = seed_data["song_identities"][0], seed_data["song_identities"][1]
    for song in (old_song, new_song):
        db.library.remove_song_tags(song)  # the seed gives them different tags; start equal
        _claim(db, song)

    _old_write(db, _writes(old_song, 1), WORKER)
    _execute_deferred_writes(db, _writes(new_song, 1), WORKER)

    old, new = _snapshot(db, old_song), _snapshot(db, new_song)
    assert new == old
    assert len(new["streams"]) == 24 and len(new["vectors"]) == 2 and len(new["embedding_streams"]) == 2
    assert new["claims"] == [(0,)]  # the claim was released


def test_a_song_write_resolves_once_and_inserts_streams_once(db, seed_data) -> None:
    """Before (measured 2026-11-16): 104 statements, 48 stream inserts (24 streams,
    once per backbone) and 9 resolutions of the same song (18 lookups). After: 40.

    45 since 2026-11-28: saving new outputs also sends the song back to calibration
    (one state transition, 5 statements) so its moods and shares are decided again."""
    from nomarr.services.workers.discovery_worker import _execute_deferred_writes

    song = seed_data["song_identities"][0]
    _claim(db, song)
    counts = _counted(db, lambda: _execute_deferred_writes(db, _writes(song, 1), WORKER))
    print("\nstatements:", sum(counts.values()), dict(counts.most_common()))

    assert counts["INSERT ml_output_streams"] == 1  # all 24 streams in one multi-row insert
    assert counts["DELETE ml_output_streams"] == 1
    assert counts["SELECT libraries"] == 1  # the song's library is looked up once...
    # ...and the song once; the other two song reads belong to the guarded writes
    # themselves (chromaprint compare-and-set, last-tagged only moves forward).
    assert counts["SELECT songs"] == 3
    assert sum(counts.values()) <= 45
