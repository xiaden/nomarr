"""Build, save and load one backbone's library-wide section index.

Built from the per-patch embedding streams Nomarr stores at analysis time (ADR-038):
each processed song is cut into sections with the backbone's section threshold, and
its sections' medoids and weights are stacked into a :class:`SectionIndex`. Nothing
is re-analysed. The index is cached as one ``.npz`` file per (backbone, threshold) so
a restart does not rebuild it; a new threshold simply means a new file.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections, song_sections
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import OutdatedCacheError
from nomarr.helpers.npz_mmap_helper import npz_member, read_npz_meta
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

INDEX_FORMAT = 2  # 2: arrays memory-mapped, song paths in the JSON meta (no pickle); older files are rebuilt


@dataclass(frozen=True)
class SectionIndexInfo:
    """What a cached index was built from."""

    backbone: str
    threshold: float
    songs: int
    sections: int
    built_at_ms: int


def index_file(cache_dir: Path, backbone: str, threshold: float) -> Path:
    """The cache file for one backbone at one threshold."""
    return cache_dir / f"sections-{backbone}-{threshold:.2f}.npz"


def processed_songs(db: Database) -> list[SongIdentity]:
    """Every processed song across libraries, as locators."""
    songs: list[SongIdentity] = []
    for library in db.library.list_libraries():
        if not library.library_uuid:
            continue
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        songs += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    return songs


def build_section_index(
    db: Database,
    backbone: str,
    threshold: float,
    *,
    progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[list[SongIdentity], SectionIndex]:
    """Cut every processed song's stored stream into sections and stack them.

    Songs without a stream for *backbone*, or with nothing audible, are left out.
    ``progress(done, total)`` is called every 250 songs; ``should_stop()`` aborts
    with ``InterruptedError``.
    """
    songs = processed_songs(db)
    keys: list[SongIdentity] = []
    sections: list[SongSections] = []
    for done, song in enumerate(songs, start=1):
        if should_stop is not None and should_stop():
            raise InterruptedError("Section index build cancelled")
        stream = db.ml.get_embedding_stream(song, backbone)
        if stream is not None:
            cut = song_sections(stream_embeddings(stream), stream_loudness_db(stream), threshold)
            if cut is not None:
                keys.append(song)
                sections.append(cut)
        if progress is not None and (done % 250 == 0 or done == len(songs)):
            progress(done, len(songs))
    return keys, SectionIndex(keys, sections)


def save_section_index(
    path: Path, backbone: str, threshold: float, keys: list[SongIdentity], index: SectionIndex
) -> None:
    """Write the index atomically (a reader never sees a half-written file), uncompressed so it can be mapped."""
    path.parent.mkdir(parents=True, exist_ok=True)
    vectors, weights, counts = index.to_arrays()
    libraries = sorted({k.library.library_uuid for k in keys})
    meta = {
        "format": INDEX_FORMAT,
        "backbone": backbone,
        "threshold": threshold,
        "built_at_ms": now_ms().value,
        "libraries": libraries,
        "song_paths": [k.normalized_path for k in keys],
    }
    library_ids = {uuid: i for i, uuid in enumerate(libraries)}
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(
        tmp,
        vectors=vectors,
        weights=weights,
        counts=counts,
        song_library=np.array([library_ids[k.library.library_uuid] for k in keys], dtype=np.int32),
        meta=np.array(json.dumps(meta)),
    )
    os.replace(tmp, path)


def is_current_section_index(path: Path) -> bool:
    """Whether *path* is a section index file :func:`load_section_index` would accept (reads only its meta)."""
    meta = read_npz_meta(path)
    return meta is not None and meta.get("format") == INDEX_FORMAT


def load_section_index(path: Path) -> tuple[SectionIndexInfo, list[SongIdentity], SectionIndex]:
    """Read an index written by :func:`save_section_index`.

    Raises:
        FileNotFoundError: no index at *path*.
        OutdatedCacheError: the file is from another format version (rebuild it).

    """
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["meta"]))
        if meta.get("format") != INDEX_FORMAT:
            msg = f"Section index {path.name} has format {meta.get('format')}, expected {INDEX_FORMAT}"
            raise OutdatedCacheError(msg)
        libraries = [LibraryIdentity(library_uuid=uuid) for uuid in meta["libraries"]]
        keys = [
            SongIdentity(library=libraries[int(lib)], normalized_path=str(p))
            for lib, p in zip(data["song_library"], meta["song_paths"], strict=True)
        ]
        counts = data["counts"]
    # The vectors (about 1.3 GB for effnet over 46k songs) are mapped, not read: the page cache
    # holds them, and the process keeps no private copy.
    index = SectionIndex.from_arrays(keys, npz_member(path, "vectors"), npz_member(path, "weights"), counts)
    info = SectionIndexInfo(
        backbone=meta["backbone"],
        threshold=float(meta["threshold"]),
        songs=len(keys),
        sections=int(index.vectors.shape[0]),
        built_at_ms=int(meta["built_at_ms"]),
    )
    return info, keys, index
