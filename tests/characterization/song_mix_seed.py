"""Generated libraries with vectors for song path and song alchemy tests (real PostgreSQL + pgvector)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import numpy as np
from sqlalchemy import text

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_CHUNK = 2000


class _Lines:
    """A read-only file object over text lines, for COPY."""

    def __init__(self, lines) -> None:
        self._lines = iter(lines)
        self._rest = ""

    def read(self, size: int = -1) -> str:
        while size < 0 or len(self._rest) < size:
            line = next(self._lines, None)
            if line is None:
                break
            self._rest += line
        out, self._rest = (self._rest, "") if size < 0 else (self._rest[:size], self._rest[size:])
        return out


@dataclass(frozen=True)
class SeededLibrary:
    """What a seeded library holds, for assertions."""

    library_uuid: str
    backbone: str
    songs: list[SongIdentity]
    vectors: np.ndarray  # unit rows, in ``songs`` order
    artists: list[str]
    clusters: np.ndarray  # cluster number of each song


def seed_library(
    engine, backbone: str, count: int, dim: int, *, artists: int, clusters: int, copies: int = 0, seed: int = 7
) -> SeededLibrary:
    """Insert *count* songs with cold vectors, title and artist tags, and a cold HNSW index.

    Songs sit in *clusters* gaussian clumps. The last *copies* songs are library copies (same title and
    artist, a slightly moved vector) of the first *copies* songs. Vectors are written as half precision, as stored.
    """
    rng = np.random.default_rng(seed)
    centres = rng.standard_normal((clusters, dim)).astype(np.float32)
    centres /= np.linalg.norm(centres, axis=1, keepdims=True)
    which = rng.integers(0, clusters, count)
    vectors = centres[which] + rng.standard_normal((count, dim)).astype(np.float32) * (0.9 / np.sqrt(dim))
    artist_of = rng.integers(0, artists, count)
    if copies:
        vectors[count - copies :] = vectors[:copies] + rng.standard_normal((copies, dim)).astype(np.float32) * 0.01
        which[count - copies :] = which[:copies]
        artist_of[count - copies :] = artist_of[:copies]
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors.astype(np.float16).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    titles = [f"Song {i % (count - copies)}" for i in range(count)]
    names = [f"Artist {a}" for a in artist_of]

    library_uuid = str(uuid.uuid4())
    with engine.begin() as conn:
        library_id = conn.execute(
            text(
                "INSERT INTO libraries (library_uuid, name, path, library_type, created_at, updated_at) "
                "VALUES (:u, :n, :p, 'music', 1, 1) RETURNING id"
            ),
            {"u": library_uuid, "n": f"mix-{library_uuid}", "p": f"/mix/{library_uuid}"},
        ).scalar_one()
        song_ids: list[int] = []
        for start in range(0, count, _CHUNK):
            rows = [{"l": library_id, "p": f"s{i}.flac"} for i in range(start, min(start + _CHUNK, count))]
            result = conn.execute(
                text(
                    "INSERT INTO songs (library_id, path, normalized_path, file_size, modified_time, "
                    "duration_seconds, needs_tagging, is_valid, tagged, created_at) "
                    "SELECT :l, p, p, 1, 1, 180, 0, 1, 0, 1 FROM unnest(CAST(:ps AS text[])) AS p "
                    "RETURNING id, path"
                ),
                {"l": library_id, "ps": [r["p"] for r in rows]},
            )
            by_path = {path: sid for sid, path in result}
            song_ids.extend(by_path[r["p"]] for r in rows)
        raw = conn.connection.cursor()
        for start in range(0, count, _CHUNK):
            stop = min(start + _CHUNK, count)
            lines = (
                f"{song_ids[i]}\t{backbone}\t{dim}\ttest\t["
                + ",".join(f"{v:.6g}" for v in vectors[i])
                + "]\tcold\t1\t1\n"
                for i in range(start, stop)
            )
            raw.copy_expert(
                "COPY embeddings (song_id, backbone_id, embed_dim, model_suite_hash, embedding, tier, created_at, "
                "updated_at) FROM STDIN",
                _Lines(lines),
            )
        for name, values in (("title", titles), ("artist", names)):
            distinct = sorted(set(values))
            conn.execute(
                text(
                    "INSERT INTO tags (namespace, name, value) SELECT 'default', :n, v FROM unnest(CAST(:vs AS text[])) AS v ON CONFLICT DO NOTHING"
                ),
                {"n": name, "vs": distinct},
            )
            conn.execute(
                text(
                    "INSERT INTO song_tags (song_id, tag_id, confidence, source, created_at) "
                    "SELECT s.id, t.id, 1.0, 'nomarr', 1 FROM unnest(CAST(:ids AS int[]), CAST(:vs AS text[])) AS u(sid, v) "
                    "JOIN songs s ON s.id = u.sid JOIN tags t ON t.namespace = 'default' AND t.name = :n AND t.value = u.v"
                ),
                {"n": name, "ids": song_ids, "vs": values},
            )
    index_sql = (
        f"CREATE INDEX IF NOT EXISTS ix_embeddings_cold_hnsw_{backbone} ON embeddings "
        f"USING hnsw ((embedding::halfvec({dim})) halfvec_cosine_ops) WITH (m = 16, ef_construction = 200) "
        f"WHERE tier = 'cold' AND backbone_id = '{backbone}'"
    )
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("SET maintenance_work_mem = '1GB'"))
        conn.execute(text(index_sql))
        # Without fresh statistics the planner may skip the vector index, depending on when autovacuum last ran.
        conn.execute(text("ANALYZE libraries, songs, embeddings, tags, song_tags"))
    identity = LibraryIdentity(library_uuid=library_uuid)
    return SeededLibrary(
        library_uuid=library_uuid,
        backbone=backbone,
        songs=[SongIdentity(library=identity, normalized_path=f"s{i}.flac") for i in range(count)],
        vectors=vectors,
        artists=names,
        clusters=which,
    )


def remove_library(engine, seeded: SeededLibrary) -> None:
    """Delete the library with its songs, embeddings and song tags (cascade), and the backbone's index."""
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM libraries WHERE library_uuid = :u"), {"u": seeded.library_uuid})
        conn.execute(text(f"DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_{seeded.backbone}"))
