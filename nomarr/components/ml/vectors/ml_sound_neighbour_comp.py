"""Each song's nearest songs by sound: a library-wide neighbour index over one backbone's vectors.

Built from the stored cold vectors (no models run): every song's ``NEIGHBOURS``
most similar songs by cosine, most similar first, the song itself left out.
The whole library takes about two minutes on CPU, so it is built in the
background and cached as an ``.npz``; reading a song's neighbours is then a
lookup. The index records the vectors' signature at build time, so a caller can
tell when songs were added, re-analysed or removed since.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.helpers.exceptions import OutdatedCacheError
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

# Enough that VOTERS (60) remain after genre_sound skips same-artist and untagged neighbours (the maintainer
# 2026-12-21: 200 for now, then measure). Format 2: an older 60-neighbour file is rebuilt.
NEIGHBOURS = 200
FORMAT = 2
_BLOCK = 1024


@dataclass
class SoundNeighbourIndex:
    """``neighbours[i]`` are positions in ``songs`` of song *i*'s nearest songs, most similar first."""

    backbone: str
    songs: tuple[SongIdentity, ...]
    neighbours: np.ndarray  # [songs, NEIGHBOURS] int32
    similarity: np.ndarray  # [songs, NEIGHBOURS] float16 cosine
    signature: ColdVectorSignature
    built_at_ms: int
    position: dict[SongIdentity, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.position:
            self.position.update({song: i for i, song in enumerate(self.songs)})


def nearest_songs(
    vectors: np.ndarray,
    k: int = NEIGHBOURS,
    *,
    progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Exact cosine top-*k* for every row against all rows, excluding itself: ``(positions, similarity)``.

    Rows are compared in blocks so memory stays at one ``[block, songs]`` score matrix.
    Raises ``InterruptedError`` when *should_stop* turns true between blocks.
    """
    count = vectors.shape[0]
    k = min(k, max(count - 1, 0))
    positions = np.zeros((count, k), dtype=np.int32)
    similarity = np.zeros((count, k), dtype=np.float16)
    if count == 0 or k == 0:
        return positions, similarity
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    unit = (vectors / np.where(norms > 0, norms, 1.0)).astype(np.float32)
    for start in range(0, count, _BLOCK):
        if should_stop is not None and should_stop():
            raise InterruptedError
        stop = min(start + _BLOCK, count)
        scores = unit[start:stop] @ unit.T
        rows = np.arange(stop - start)
        scores[rows, start + rows] = -np.inf  # never your own neighbour
        top = np.argpartition(-scores, k - 1, axis=1)[:, :k]
        top_scores = np.take_along_axis(scores, top, axis=1)
        order = np.argsort(-top_scores, axis=1, kind="stable")
        positions[start:stop] = np.take_along_axis(top, order, axis=1)
        similarity[start:stop] = np.take_along_axis(top_scores, order, axis=1)
        if progress is not None:
            progress(stop, count)
    return positions, similarity


def sound_neighbour_file(cache_dir: Path, backbone: str) -> Path:
    """Where the index for *backbone* is cached."""
    return cache_dir / f"sound-neighbours-{backbone}.npz"


def save_sound_neighbour_index(path: Path, index: SoundNeighbourIndex) -> None:
    """Write the index atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    libraries = sorted({song.library.library_uuid for song in index.songs})
    library_ids = {uuid: i for i, uuid in enumerate(libraries)}
    meta = {
        "format": FORMAT,
        "backbone": index.backbone,
        "built_at_ms": index.built_at_ms,
        "libraries": libraries,
        "signature": [index.signature.count, index.signature.last_updated_ms],
    }
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(
        tmp,
        neighbours=index.neighbours.astype(np.int32),
        similarity=index.similarity.astype(np.float16),
        song_library=np.array([library_ids[s.library.library_uuid] for s in index.songs], dtype=np.int32),
        song_path=np.array([s.normalized_path for s in index.songs], dtype=object),
        meta=np.array(json.dumps(meta)),
    )
    os.replace(tmp, path)


def load_sound_neighbour_index(path: Path) -> SoundNeighbourIndex:
    """Read an index written by :func:`save_sound_neighbour_index`.

    Raises:
        FileNotFoundError: no index at *path*.
        OutdatedCacheError: written by another format version (rebuild it).

    """
    with np.load(path, allow_pickle=True) as data:
        meta = json.loads(str(data["meta"]))
        if meta.get("format") != FORMAT:
            msg = f"Sound neighbour index {path.name} is from another version; rebuild it"
            raise OutdatedCacheError(msg)
        libraries = [LibraryIdentity(library_uuid=uuid) for uuid in meta["libraries"]]
        songs = tuple(
            SongIdentity(library=libraries[int(lib)], normalized_path=str(p))
            for lib, p in zip(data["song_library"], data["song_path"], strict=True)
        )
        neighbours = np.asarray(data["neighbours"], dtype=np.int32)
        similarity = np.asarray(data["similarity"], dtype=np.float16)
    count, updated = meta["signature"]
    return SoundNeighbourIndex(
        backbone=str(meta["backbone"]),
        songs=songs,
        neighbours=neighbours,
        similarity=similarity,
        signature=ColdVectorSignature(count=int(count), last_updated_ms=int(updated)),
        built_at_ms=int(meta["built_at_ms"]),
    )


def build_sound_neighbour_index(
    songs: tuple[SongIdentity, ...],
    vectors: np.ndarray,
    backbone: str,
    signature: ColdVectorSignature,
    *,
    progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> SoundNeighbourIndex:
    """Neighbour index for *songs* (``vectors[i]`` is ``songs[i]``'s vector)."""
    positions, similarity = nearest_songs(vectors, progress=progress, should_stop=should_stop)
    return SoundNeighbourIndex(
        backbone=backbone,
        songs=songs,
        neighbours=positions,
        similarity=similarity,
        signature=signature,
        built_at_ms=now_ms().value,
    )
