"""``build_library_path_in_library`` gives the result the database lookup gave, with no database."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.infrastructure.path_comp import build_library_path_from_input, build_library_path_in_library
from nomarr.helpers.dataclasses.library_dataclass import Library

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.unit]

_SPEC = "20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked"


def _db(*libraries: Library) -> MagicMock:
    db = MagicMock()
    db.library.list_libraries.return_value = list(libraries)
    return db


def _same(a, b) -> None:
    assert (a.status, a.absolute, a.relative, a.library_id, a.reason) == (
        b.status,
        b.absolute,
        b.relative,
        b.library_id,
        b.reason,
    )


@pytest.mark.spec(_SPEC)
def test_nested_library_root_gives_the_same_valid_path_as_the_lookup(tmp_path: Path) -> None:
    parent = Library(name="parent", root_path=str(tmp_path))
    child = Library(name="child", root_path=str(tmp_path / "sub"))
    track = str(tmp_path / "sub" / "a.mp3")

    looked_up = build_library_path_from_input(track, _db(parent, child))
    direct = build_library_path_in_library(track, child.name, child.root_path)

    assert looked_up.library_id == "child"
    _same(direct, looked_up)
    # The scan holds the OUTER library: the file is still valid, relative to that root.
    outer = build_library_path_in_library(track, parent.name, parent.root_path)
    assert outer.is_valid()
    assert outer.relative == "sub/a.mp3"


@pytest.mark.spec(_SPEC)
def test_symlinked_root_is_canonicalised_like_the_lookup(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    library = Library(name="lib", root_path=str(link))
    track = str(link / "a.mp3")

    _same(
        build_library_path_in_library(track, library.name, library.root_path),
        build_library_path_from_input(track, _db(library)),
    )
    assert build_library_path_in_library(track, library.name, library.root_path).absolute == real / "a.mp3"


@pytest.mark.spec(_SPEC)
def test_disabled_library_still_validates_like_the_lookup(tmp_path: Path) -> None:
    library = Library(name="off", root_path=str(tmp_path), is_enabled=False)
    track = str(tmp_path / "a.mp3")

    direct = build_library_path_in_library(track, library.name, library.root_path)

    assert direct.is_valid()
    _same(direct, build_library_path_from_input(track, _db(library)))


@pytest.mark.spec(_SPEC)
def test_path_outside_the_library_root_is_invalid_config(tmp_path: Path) -> None:
    root = tmp_path / "lib"
    root.mkdir()
    library = Library(name="lib", root_path=str(root))
    track = str(tmp_path / "elsewhere" / "a.mp3")

    direct = build_library_path_in_library(track, library.name, library.root_path)

    assert direct.status == "invalid_config"
    assert not direct.is_valid()
    assert not build_library_path_from_input(track, _db(library)).is_valid()


@pytest.mark.spec(_SPEC)
def test_canonicalisation_failure_of_the_root_is_a_filesystem_fact(tmp_path: Path) -> None:
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    library = Library(name="lib", root_path=str(loop))

    direct = build_library_path_in_library(str(tmp_path / "a.mp3"), library.name, library.root_path)

    assert direct.status == "unknown"
    assert direct.fs_fact is not None
    assert direct.library_id == "lib"


@pytest.mark.spec(_SPEC)
def test_a_caller_supplied_canonical_root_is_used_without_canonicalising_again(tmp_path: Path) -> None:
    """The scan canonicalises the root once per folder and passes it in."""
    library = Library(name="lib", root_path=str(tmp_path / "does" / ".." / "not-used"))

    result = build_library_path_in_library(
        str(tmp_path / "a.mp3"), library.name, library.root_path, canonical_root=tmp_path
    )

    assert result.is_valid()
    assert result.relative == "a.mp3"
