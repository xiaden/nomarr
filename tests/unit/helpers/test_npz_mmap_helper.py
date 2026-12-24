"""Cached indexes are memory-mapped, not read into RAM.

The section index vectors (about 1.3 GB for effnet) are mapped out of the existing uncompressed .npz
cache files instead of read into memory.

| Requirement | Test |
|---|---|
| A stored member comes back mapped, with the saved values | test_stored_member_is_mapped_with_saved_values |
| A compressed member still loads (cannot be mapped) | test_compressed_member_falls_back_to_a_read |
| A loaded section index keeps its vectors mapped, scoring unchanged | test_section_index_vectors_stay_mapped |
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.helpers.npz_mmap_helper import npz_member

if TYPE_CHECKING:
    from pathlib import Path


def _is_mapped(array: np.ndarray) -> bool:
    base: object = array
    while base is not None:
        if isinstance(base, np.memmap):
            return True
        base = getattr(base, "base", None)
    return False


@pytest.mark.spec("20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped")
@pytest.mark.unit
def test_stored_member_is_mapped_with_saved_values(tmp_path: Path) -> None:
    vectors = np.random.default_rng(0).normal(size=(70, 9)).astype(np.float16)
    path = tmp_path / "x.npz"
    np.savez(path, vectors=vectors, other=np.arange(5), names=np.array(["a", "b"], dtype=object))
    mapped = npz_member(path, "vectors")
    assert _is_mapped(mapped)
    assert mapped.dtype == np.float16
    assert np.array_equal(mapped, vectors)
    assert np.array_equal(npz_member(path, "other"), np.arange(5))


@pytest.mark.spec("20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped")
@pytest.mark.unit
def test_compressed_member_falls_back_to_a_read(tmp_path: Path) -> None:
    path = tmp_path / "c.npz"
    np.savez_compressed(path, vectors=np.eye(4, dtype=np.float32))
    loaded = npz_member(path, "vectors")
    assert not _is_mapped(loaded)
    assert np.array_equal(loaded, np.eye(4, dtype=np.float32))


@pytest.mark.spec("20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped")
@pytest.mark.unit
def test_section_index_vectors_stay_mapped(tmp_path: Path) -> None:
    from nomarr.components.ml.segmentation.ml_section_index_comp import load_section_index, save_section_index
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

    rng = np.random.default_rng(2)
    keys = [SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=f"s/{i}.m4a") for i in range(4)]
    sections = []
    for k in (2, 1, 3, 2):
        v = rng.normal(size=(k, 6)).astype(np.float32)
        sections.append(SongSections(v / np.linalg.norm(v, axis=1, keepdims=True), np.full(k, 1 / k, np.float32)))
    index = SectionIndex(keys, sections)
    path = tmp_path / "sections-effnet-0.60.npz"
    save_section_index(path, "effnet", 0.6, keys, index)

    _info, _keys, loaded = load_section_index(path)
    assert _is_mapped(loaded.vectors)
    assert _is_mapped(loaded.weights)
    with np.load(path, allow_pickle=False) as data:  # raises if any member is a pickled object array
        assert all(data[name] is not None for name in data.files)
    assert _keys == keys
    assert np.array_equal(loaded.scores(sections[1]), index.scores(sections[1]))
