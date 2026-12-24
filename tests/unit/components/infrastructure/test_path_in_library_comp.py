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


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("it is made canonical, with symlinks and '..' resolved")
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


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
def test_path_outside_the_library_root_is_invalid_config(tmp_path: Path) -> None:
    root = tmp_path / "lib"
    root.mkdir()
    library = Library(name="lib", root_path=str(root))
    track = str(tmp_path / "elsewhere" / "a.mp3")

    direct = build_library_path_in_library(track, library.name, library.root_path)

    assert direct.status == "invalid_config"
    assert not direct.is_valid()
    assert not build_library_path_from_input(track, _db(library)).is_valid()
