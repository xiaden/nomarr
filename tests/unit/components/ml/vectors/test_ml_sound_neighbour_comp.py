"""Tests for the sound neighbour index (each song's nearest songs by cosine)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_sound_neighbour_comp import (
    build_sound_neighbour_index,
    load_sound_neighbour_index,
    nearest_songs,
    save_sound_neighbour_index,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature

if TYPE_CHECKING:
    from pathlib import Path

_LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")


def _songs(count: int) -> tuple[SongIdentity, ...]:
    return tuple(SongIdentity(library=_LIB, normalized_path=f"{i}.flac") for i in range(count))


# Spec: a song's neighbours are the other songs by cosine, most similar first, never itself.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
def test_nearest_songs_are_by_cosine_most_similar_first_without_self() -> None:
    vectors = np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.5, 0.5], [2.0, 0.0]], dtype=np.float32)

    positions, similarity = nearest_songs(vectors, k=3)

    # Row 4 points the same way as row 0 (cosine 1, length ignored); row 2 is orthogonal.
    assert positions[0].tolist() == [4, 1, 3]
    assert positions[2].tolist() == [3, 1, 0]
    assert all(i not in row for i, row in enumerate(positions.tolist()))
    assert np.all(np.diff(similarity.astype(np.float32), axis=1) <= 0)


# Spec: comparing in blocks gives the same answer as comparing everything at once (the
# library is compared 1,024 songs at a time to bound memory).


# Spec: a saved index reads back the same songs, neighbours and vector signature, so a
# restart reuses it and a changed library is noticed.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
def test_index_round_trips_through_its_file(tmp_path: Path) -> None:
    rng = np.random.default_rng(3)
    songs = _songs(12)
    signature = ColdVectorSignature(count=12, last_updated_ms=1_700_000_000_000)
    index = build_sound_neighbour_index(songs, rng.standard_normal((12, 4)).astype(np.float32), "effnet", signature)
    path = tmp_path / "sound-neighbours-effnet.npz"

    save_sound_neighbour_index(path, index)
    loaded = load_sound_neighbour_index(path)

    assert loaded.songs == songs
    assert loaded.backbone == "effnet"
    assert loaded.signature == signature
    assert np.array_equal(loaded.neighbours, index.neighbours)
    assert np.array_equal(loaded.similarity, index.similarity)
    assert loaded.position[songs[5]] == 5


# Spec: the cached arrays come back memory-mapped (not read into RAM) and the file needs no pickle.
@pytest.mark.spec("20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped")
@pytest.mark.unit
@pytest.mark.proves("stored uncompressed and memory-mapped when the index is loaded")
def test_the_neighbour_arrays_load_memory_mapped_from_a_pickle_free_file(tmp_path: Path) -> None:
    songs = _songs(6)
    signature = ColdVectorSignature(count=6, last_updated_ms=1)
    index = build_sound_neighbour_index(songs, np.random.default_rng(4).standard_normal((6, 3)), "effnet", signature)
    path = tmp_path / "sound-neighbours-effnet.npz"
    save_sound_neighbour_index(path, index)

    with np.load(path, allow_pickle=False) as data:  # raises if any member is a pickled object array
        assert all(data[name] is not None for name in data.files)
    loaded = load_sound_neighbour_index(path)

    assert isinstance(loaded.neighbours, np.memmap)
    assert isinstance(loaded.similarity, np.memmap)


# Spec: stopping a build between blocks abandons it instead of finishing.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
def test_build_stops_when_asked() -> None:
    with pytest.raises(InterruptedError):
        nearest_songs(np.ones((4, 2), dtype=np.float32), k=2, should_stop=lambda: True)


# Spec: an index of another format (60 neighbours) is refused, so the service rebuilds it instead of
# serving too few neighbours.
@pytest.mark.spec("20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg")
@pytest.mark.unit
def test_an_older_format_file_is_refused(tmp_path: Path) -> None:
    import json

    songs = _songs(3)
    signature = ColdVectorSignature(count=3, last_updated_ms=1)
    index = build_sound_neighbour_index(songs, np.eye(3, dtype=np.float32), "effnet", signature)
    path = tmp_path / "sound-neighbours-effnet.npz"
    save_sound_neighbour_index(path, index)
    with np.load(path, allow_pickle=False) as data:
        arrays = {name: data[name] for name in data.files}
    meta = json.loads(str(arrays["meta"]))
    meta["format"] = 1
    arrays["meta"] = np.array(json.dumps(meta))
    np.savez(path, **arrays)

    with pytest.raises(ValueError, match="another version"):
        load_sound_neighbour_index(path)
