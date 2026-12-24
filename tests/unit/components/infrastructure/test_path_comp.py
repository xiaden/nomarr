"""RED tests for the Part-B resolution migration in ``path_comp``.

These tests are authored against the DD contract (``DD-canonical-filesystem-access-contract``
§8.2, ADR-050 items 1 and 4) before the production migration lands. Resolution is
config/semantic-only: the builders must drop ``check_disk``, never return ``not_found``,
and surface every filesystem-derived failure as ``status="unknown"`` with an ``FsFact``
instead of leaking a bare ``OSError``.

The tests fail on the Part-A-only tree by assertion (a missing file resolves to ``valid``
only when no disk probe happens; the ``check_disk`` parameter must be gone).
"""

from __future__ import annotations

import errno
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.infrastructure import path_comp as path_comp_module
from nomarr.components.infrastructure.path_comp import (
    build_library_path_from_db,
    build_library_path_from_input,
)
from nomarr.helpers.dataclasses.library_dataclass import Library

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.unit]


def _library(root: Path, name: str = "lib1") -> Library:
    """Build a domain library rooted at ``root``."""
    return Library(name=name, root_path=str(root), is_enabled=True)


def _mock_db(library: Library | None, libraries: list[Library] | None = None) -> MagicMock:
    """Mock only the persistence facade used by path resolution."""
    db = MagicMock()
    db.library.get_library_by_name.return_value = library
    if libraries is None:
        libraries = [library] if library is not None else []
    db.library.list_libraries.return_value = libraries
    return db


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Path resolution checks validity without existence checks.")
def test_build_library_path_from_db_missing_file_is_valid_without_disk_probe(tmp_path: Path) -> None:
    """A config-resolvable missing file is ``valid`` — proof that no existence probe ran."""
    library = _library(tmp_path)
    db = _mock_db(library)

    result = build_library_path_from_db(stored_path="gone.mp3", db=db, library_id=library.name)

    assert result.status != "not_found"
    assert result.status == "valid"
    assert result.is_valid() is True


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Path resolution checks validity without existence checks.")
def test_build_library_path_from_input_missing_file_is_valid_without_disk_probe(tmp_path: Path) -> None:
    """``build_library_path_from_input`` must not preflight ``Path.exists()``/``is_file()``."""
    library = _library(tmp_path)
    db = _mock_db(library, [library])

    result = build_library_path_from_input(str(tmp_path / "gone.mp3"), db)

    assert result.status != "not_found"
    assert result.status == "valid"
    assert result.is_valid() is True


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_resolution_canonicalisation_failure_returns_unknown_with_fs_fact(tmp_path: Path) -> None:
    """A symlink loop is a filesystem-derived failure: ``unknown`` + ``invalid_path`` fact."""
    library = _library(tmp_path)
    db = _mock_db(library, [library])
    loop = tmp_path / "loop.mp3"
    loop.symlink_to(loop)

    try:
        result = build_library_path_from_input(str(loop), db)
    except (OSError, RuntimeError) as exc:  # pragma: no cover - RED on the Part-A-only tree
        pytest.fail(f"canonicalisation failure must be a typed fact, not {type(exc).__name__}: {exc}")

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.kind == "invalid_path"


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_resolution_does_not_escape_bare_oserror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A transient ``OSError`` during canonicalisation is classified, never propagated raw."""
    library = _library(tmp_path)
    db = _mock_db(library)

    def _stale(path: object, *, strict: bool) -> Path:
        raise OSError(errno.ESTALE, "Stale file handle")

    # Cover both ``from ... import canonicalize`` and ``fs_contract.canonicalize`` call styles.
    monkeypatch.setattr(path_comp_module, "canonicalize", _stale, raising=False)
    monkeypatch.setattr("nomarr.helpers.fs_contract.canonicalize", _stale, raising=False)

    try:
        result = build_library_path_from_db(stored_path="song.mp3", db=db, library_id=library.name)
    except OSError as exc:  # pragma: no cover - RED on the Part-A-only tree
        pytest.fail(f"a bare OSError escaped resolution: {exc!r}")

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.kind == "storage_unavailable"


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_build_library_path_from_input_containment_failure_returns_unknown_with_fs_fact(tmp_path: Path) -> None:
    """``find_library_containing_path`` raising ``FilesystemError`` -> ``unknown`` + fact.

    The queried path canonicalises normally; the failure comes from resolving the
    configured library root, so this exercises the containment-search branch (D-B3)
    rather than the earlier input-path canonicalisation branch.
    """
    loop = tmp_path / "loop"
    loop.symlink_to(loop, target_is_directory=True)
    db = _mock_db(_library(loop))

    result = build_library_path_from_input(str(tmp_path / "song.mp3"), db)

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.kind == "invalid_path"


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_build_library_path_from_db_containment_failure_returns_unknown_with_fs_fact(tmp_path: Path) -> None:
    """The ``library_id is None`` containment search maps ``FilesystemError`` to a fact.

    The stored path canonicalises normally; resolving the library root raises, so the
    failure is attributed to the containment search (D-B3), never to the stored path.
    """
    loop = tmp_path / "loop"
    loop.symlink_to(loop, target_is_directory=True)
    db = _mock_db(_library(loop))

    result = build_library_path_from_db(stored_path=str(tmp_path / "song.mp3"), db=db, library_id=None)

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.kind == "invalid_path"


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
def test_build_library_path_from_input_outside_all_roots_is_invalid_config(tmp_path: Path) -> None:
    """A path outside every configured root is a config miss, not a filesystem fact."""
    other_root = tmp_path / "elsewhere"
    other_root.mkdir()
    library = _library(other_root)
    db = _mock_db(library, [library])

    result = build_library_path_from_input(str(tmp_path / "outside.mp3"), db)

    assert result.status == "invalid_config"
    assert result.fs_fact is None


@pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
@pytest.mark.parametrize("library", [None, _library("/nonexistent", name="gone-lib")], ids=["missing", "disabled"])
@pytest.mark.proves("When a request names a library, song, tag, scan or folder that does not exist")
def test_build_library_path_from_db_unknown_or_disabled_library_is_invalid_config(
    library: Library | None,
) -> None:
    """A missing/disabled named library is a config/semantic condition, not ``unknown``."""
    if library is not None:
        library = Library(
            name=library.name,
            root_path=library.root_path,
            is_enabled=False,
        )
    db = _mock_db(library)

    result = build_library_path_from_db(stored_path="song.mp3", db=db, library_id="gone-lib")

    assert result.status == "invalid_config"
    assert result.fs_fact is None


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_build_library_path_from_db_named_library_broken_root_returns_unknown_with_fs_fact(
    tmp_path: Path,
) -> None:
    """A named library whose own root cannot be canonicalised is ``unknown`` + ``invalid_path``.

    Round-1 coverage exercised only the ``library_id=None`` containment-search branch; this
    exercises the named-library branch where the library exists and is enabled but its
    configured ``root_path`` itself fails canonicalisation (D-B3).
    """
    loop = tmp_path / "loop"
    loop.symlink_to(loop, target_is_directory=True)
    library = _library(loop, name="broken-lib")
    db = _mock_db(library)

    result = build_library_path_from_db(stored_path="song.mp3", db=db, library_id="broken-lib")

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.kind == "invalid_path"
    assert result.library_id == "broken-lib"


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves(
    "paths read back from the database, which are checked again against the current root because a root can change after a row was stored"
)
def test_build_library_path_from_db_stored_path_outside_named_root_is_invalid_config(tmp_path: Path) -> None:
    """A stored path under a different root than its *named* library is config drift.

    The named library exists and is enabled and the stored path canonicalises; it is
    simply no longer relative to the library's *current* root, so this is
    ``invalid_config`` with no filesystem fact (D-B1).
    """
    root = tmp_path / "libA"
    root.mkdir()
    library = _library(root, name="libA")
    db = _mock_db(library, [library])

    result = build_library_path_from_db(
        stored_path=str(tmp_path / "libB" / "song.mp3"),
        db=db,
        library_id="libA",
    )

    assert result.status == "invalid_config"
    assert result.fs_fact is None
    assert result.reason is not None
    assert "no longer within library root" in result.reason


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves(
    "paths read back from the database, which are checked again against the current root because a root can change after a row was stored"
)
def test_build_library_path_from_db_stored_path_outside_all_roots_is_invalid_config(tmp_path: Path) -> None:
    """An unnamed stored path contained by no configured root is a config miss, not a fact."""
    db = _mock_db(None)

    result = build_library_path_from_db(stored_path=str(tmp_path / "song.mp3"), db=db, library_id=None)

    assert result.status == "invalid_config"
    assert result.fs_fact is None
    assert result.reason == "Stored path is outside all configured library roots"


@pytest.mark.spec("20261221-073410-a-file-counts-as-audio-for-scanning-by-its-lower-cased-extension")
@pytest.mark.proves("when its lower-cased extension is in the supported-audio")
def test_build_library_path_from_input_non_audio_extension_is_invalid_config(tmp_path: Path) -> None:
    """A path inside a configured root with a non-audio extension is ``invalid_config``.

    The extension check is a config/semantic property (no disk probe); it must not be
    reported as ``unknown`` or ``valid``.
    """
    library = _library(tmp_path)
    db = _mock_db(library, [library])

    result = build_library_path_from_input(str(tmp_path / "notes.txt"), db)

    assert result.status == "invalid_config"
    assert result.fs_fact is None
    assert result.reason == "Not a supported audio file format"
    assert result.is_valid() is False


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_build_library_path_from_db_named_stored_path_symlink_loop_is_unknown_with_fs_fact(tmp_path: Path) -> None:
    """A named library whose *stored path* canonicalisation fails is ``unknown`` + fact.

    The library root canonicalises fine; the loop is in the stored path, so the failure
    must be a typed fact (``invalid_path``), never a bare ``OSError`` (D-B3).
    """
    library = _library(tmp_path, name="lib1")
    db = _mock_db(library)
    loop = tmp_path / "stored_loop.mp3"
    loop.symlink_to(loop)

    try:
        result = build_library_path_from_db(stored_path=str(loop), db=db, library_id="lib1")
    except OSError as exc:  # pragma: no cover - would be a contract regression
        pytest.fail(f"stored-path canonicalisation failure escaped as OSError: {exc!r}")

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.presence == "unknown"
    assert result.fs_fact.kind == "invalid_path"


@pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
@pytest.mark.proves("Failures carry presence (present, absent, unknown), kind and errno")
def test_build_library_path_from_db_unnamed_stored_path_symlink_loop_is_unknown_with_fs_fact(tmp_path: Path) -> None:
    """The ``library_id=None`` branch also classifies a stored-path symlink loop."""
    db = _mock_db(None)
    loop = tmp_path / "stored_loop.mp3"
    loop.symlink_to(loop)

    try:
        result = build_library_path_from_db(stored_path=str(loop), db=db, library_id=None)
    except OSError as exc:  # pragma: no cover - would be a contract regression
        pytest.fail(f"stored-path canonicalisation failure escaped as OSError: {exc!r}")

    assert result.status == "unknown"
    assert result.fs_fact is not None
    assert result.fs_fact.presence == "unknown"
    assert result.fs_fact.kind == "invalid_path"
