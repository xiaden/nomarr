"""RED tests for the Part-B ``library_root_comp`` migration.

Authored against DD §8.2 / ADR-050 items 1 and 4: ``get_base_library_root`` classifies the
OSError before rewrapping so a transient ``ESTALE`` stays ``storage_unavailable`` (never
relabelled as a permanent config error); ``normalize_library_root`` re-raises the typed
``FilesystemError`` unchanged; ``validate_library_root`` keeps its ``OSError`` raise type
but preserves the classified errno (SEAM-1, D-B5); and ``ensure_no_overlapping_library_root``
decides containment structurally, not by matching a human-readable message (G3, D-B7).
"""

from __future__ import annotations

import errno
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.library import library_root_comp as root_comp_module
from nomarr.components.library.library_root_comp import (
    ensure_no_overlapping_library_root,
    get_base_library_root,
    normalize_library_root,
    validate_library_root,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.fs_contract import FsFact, fact_from_error

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.unit]


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_missing_raises_filesystem_error_with_fact(tmp_path: Path) -> None:
    """A missing base root raises the typed error carrying a classified fact."""
    with pytest.raises(ValueError) as exc_info:
        get_base_library_root(str(tmp_path / "nope"))

    error = exc_info.value
    assert isinstance(error, FilesystemError)
    assert error.fact.presence == "unknown"
    assert error.fact.kind == "unconfirmed_missing"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_transient_estale_stays_storage_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A transient NAS error must not be flattened into a permanent missing/config error."""
    stale = fact_from_error(OSError(errno.ESTALE, "Stale file handle"), path="/vol")
    monkeypatch.setattr(root_comp_module, "probe_fact", lambda _path: stale, raising=False)
    monkeypatch.setattr("nomarr.helpers.fs_contract.probe_fact", lambda _path: stale, raising=False)

    with pytest.raises(ValueError) as exc_info:
        get_base_library_root(str(tmp_path / "nope"))

    error = exc_info.value
    assert isinstance(error, FilesystemError)
    assert error.fact.kind == "storage_unavailable"
    assert error.fact.kind != "invalid_config"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_not_a_directory_is_wrong_resource_type(tmp_path: Path) -> None:
    """A file passed as the base root is a type error, classified by ``os.stat``."""
    file_root = tmp_path / "not_a_dir"
    file_root.write_text("x", encoding="utf-8")

    with pytest.raises(ValueError) as exc_info:
        get_base_library_root(str(file_root))

    error = exc_info.value
    assert isinstance(error, FilesystemError)
    assert error.fact.kind == "wrong_resource_type"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_never_relabels_as_invalid_config(tmp_path: Path) -> None:
    """A filesystem-derived failure keeps its kind; it is never an ``invalid_config`` label."""
    with pytest.raises(ValueError) as exc_info:
        get_base_library_root(str(tmp_path / "nope"))

    error = exc_info.value
    assert isinstance(error, FilesystemError)
    assert error.fact.kind in {"unconfirmed_missing", "resource_missing"}
    assert error.fact.kind != "invalid_config"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_normalize_library_root_reraises_filesystem_error_unchanged(tmp_path: Path) -> None:
    """The typed error and its generic ``Access denied`` message pass through unwrapped."""
    with pytest.raises(ValueError) as exc_info:
        normalize_library_root(tmp_path, "missing_dir")

    error = exc_info.value
    assert isinstance(error, FilesystemError)
    assert error.fact.kind == "unconfirmed_missing"
    assert str(error) == "Access denied"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_validate_library_root_classifies_before_composing_message(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEAM-1: the raised ``OSError`` carries the real errno so Part C can classify it."""
    missing = tmp_path / "nope"

    with pytest.raises(OSError) as missing_info:
        validate_library_root(missing)
    assert missing_info.value.errno == errno.ENOENT

    stale = fact_from_error(OSError(errno.ESTALE, "Stale file handle"), path=str(missing))
    monkeypatch.setattr(root_comp_module, "probe_fact", lambda _path: stale, raising=False)
    monkeypatch.setattr("nomarr.helpers.fs_contract.probe_fact", lambda _path: stale, raising=False)

    with pytest.raises(OSError) as stale_info:
        validate_library_root(missing)
    assert stale_info.value.errno == errno.ESTALE


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_validate_library_root_not_a_directory_reports_enotdir(tmp_path: Path) -> None:
    """An existing regular file as the root is a type error classified as ``ENOTDIR``."""
    file_root = tmp_path / "not_a_dir"
    file_root.write_text("x", encoding="utf-8")

    with pytest.raises(OSError) as exc_info:
        validate_library_root(file_root)

    assert exc_info.value.errno == errno.ENOTDIR


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_validate_library_root_empty_directory_raises(tmp_path: Path) -> None:
    """An existing but empty directory is rejected as an unusable library root."""
    empty_root = tmp_path / "empty"
    empty_root.mkdir()

    with pytest.raises(OSError, match="Library root is empty"):
        validate_library_root(empty_root)


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_overlapping_library_root_raises_when_candidate_contains_existing(tmp_path: Path) -> None:
    """REVERSE containment: an existing root nested inside the candidate is rejected."""
    nested = tmp_path / "nested"
    nested.mkdir()
    db = MagicMock()
    existing = Library(name="existing", root_path=str(nested))
    db.library.list_libraries.return_value = [existing]

    with pytest.raises(ValueError, match="Library roots must be disjoint"):
        ensure_no_overlapping_library_root(db, str(tmp_path))


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_disjoint_library_root_does_not_raise(tmp_path: Path) -> None:
    """A candidate unrelated to every existing root is accepted silently."""
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    db = MagicMock()
    existing = Library(name="existing", root_path=str(first))
    db.library.list_libraries.return_value = [existing]

    ensure_no_overlapping_library_root(db, str(second))


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_normalize_library_root_absolute_path_within_base_resolves(tmp_path: Path) -> None:
    """An existing absolute directory under the base root resolves to its canonical path.

    Existing coverage only drives the relative ``raw_root`` branch; this exercises the
    absolute branch (``raw_path.is_absolute()``) where the path is relativised to the base
    root before ``resolve_library_path`` validates it.
    """
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "song.mp3").touch()

    result = normalize_library_root(tmp_path, str(sub))

    assert result == str(sub.resolve())


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_normalize_library_root_absolute_symlink_loop_raises_filesystem_error(tmp_path: Path) -> None:
    """An absolute symlink-loop root is a typed ``FilesystemError``, never a bare ``OSError``."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop, target_is_directory=True)

    with pytest.raises(FilesystemError) as exc_info:
        normalize_library_root(tmp_path, str(loop))

    error = exc_info.value
    assert error.fact.presence == "unknown"
    assert error.fact.kind == "invalid_path"


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_ensure_no_overlapping_library_root_skips_ignored_library(tmp_path: Path) -> None:
    """The ``ignore``-match skip is exercised in both directions.

    With a matching ``ignore`` the candidate is not rejected even though it is nested in
    the existing root; without it (``ignore=None``) the same candidate must raise.
    """
    db = MagicMock()
    existing = Library(name="existing", root_path=str(tmp_path))
    db.library.list_libraries.return_value = [existing]
    candidate = str(tmp_path / "nested")

    ensure_no_overlapping_library_root(db, candidate, ignore=Library(name="existing", root_path=str(tmp_path)))

    with pytest.raises(ValueError, match="Library roots must be disjoint"):
        ensure_no_overlapping_library_root(db, candidate, ignore=None)


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_validate_library_root_permission_error_preserves_eacces(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEAM-1: an ``EACCES`` listing failure re-raises ``OSError`` preserving the errno."""

    def _denied(_self: Path) -> list[Path]:
        raise PermissionError(errno.EACCES, "denied")

    monkeypatch.setattr("pathlib.Path.iterdir", _denied)

    with pytest.raises(OSError) as exc_info:
        validate_library_root(tmp_path)

    assert isinstance(exc_info.value, OSError)
    assert exc_info.value.errno == errno.EACCES


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_validate_library_root_generic_oserror_preserves_errno(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEAM-1: a generic listing ``OSError`` re-raises ``OSError`` preserving its errno."""

    def _io_error(_self: Path) -> list[Path]:
        raise OSError(errno.EIO, "io error")

    monkeypatch.setattr("pathlib.Path.iterdir", _io_error)

    with pytest.raises(OSError) as exc_info:
        validate_library_root(tmp_path)

    assert isinstance(exc_info.value, OSError)
    assert exc_info.value.errno == errno.EIO


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_get_base_library_root_unconfigured_raises_plain_value_error() -> None:
    """An unconfigured base root is a plain config ``ValueError``, never a filesystem failure.

    ``FilesystemError`` subclasses ``ValueError``, so the exact type and message are asserted to
    distinguish the unconfigured guard from the typed filesystem failures below it.
    """
    for unconfigured in (None, ""):
        with pytest.raises(ValueError) as exc_info:
            get_base_library_root(unconfigured)

        error = exc_info.value
        assert not isinstance(error, FilesystemError)
        assert str(error) == "Library root not configured"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_symlink_loop_is_invalid_path_filesystem_error(tmp_path: Path) -> None:
    """A self-referential symlink base root fails canonicalisation as a classified fact.

    ``canonicalize`` normalises ``Path.resolve``'s ``RuntimeError`` to ``OSError(ELOOP)``; the
    base-root guard must classify that as ``invalid_path`` rather than leak a bare ``OSError``.
    """
    loop = tmp_path / "loop"
    loop.symlink_to(loop, target_is_directory=True)

    with pytest.raises(FilesystemError) as exc_info:
        get_base_library_root(str(loop))

    error = exc_info.value
    assert error.fact.presence == "unknown"
    assert error.fact.kind == "invalid_path"
    assert error.fact.errno == errno.ELOOP


@pytest.mark.spec("20261221-061019-configured-library-roots-are-a-mandatory-non-overlapping-filesystem-boun")
def test_normalize_library_root_traversal_rewraps_plain_value_error(tmp_path: Path) -> None:
    """A plain ``ValueError`` from resolution is re-wrapped with context, not passed through.

    Only the typed ``FilesystemError`` is preserved unchanged; an ordinary ``ValueError``
    (``Access denied`` from a ``..`` traversal) must be re-wrapped, and the result must stay a
    plain ``ValueError`` rather than become a ``FilesystemError``.
    """
    with pytest.raises(ValueError) as exc_info:
        normalize_library_root(tmp_path, "../outside")

    error = exc_info.value
    assert type(error) is ValueError
    assert not isinstance(error, FilesystemError)
    assert str(error) == "Library root validation failed: Access denied"


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_get_base_library_root_post_probe_stat_failure_is_transient_io(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failure in the second ``os.stat`` after a successful probe is classified, not relabelled.

    ``probe_fact`` is patched first so it does not itself call the patched ``os.stat``; the only
    failure is the post-probe stat, which must surface as a ``transient_io`` fact.
    """
    present = FsFact(presence="present", kind=None, errno=None)
    monkeypatch.setattr(root_comp_module, "probe_fact", lambda _path: present, raising=False)

    def _raise(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EIO, "io error")

    monkeypatch.setattr("nomarr.components.library.library_root_comp.os.stat", _raise)

    with pytest.raises(FilesystemError) as exc_info:
        get_base_library_root(str(tmp_path))

    error = exc_info.value
    assert error.fact.kind == "transient_io"
    assert error.fact.errno == errno.EIO


@pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
def test_validate_library_root_post_probe_stat_failure_preserves_errno(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SEAM-1: a post-probe ``os.stat`` failure raises ``OSError`` preserving the real errno."""
    present = FsFact(presence="present", kind=None, errno=None)
    monkeypatch.setattr(root_comp_module, "probe_fact", lambda _path: present, raising=False)

    def _raise(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EIO, "io error")

    monkeypatch.setattr("nomarr.components.library.library_root_comp.os.stat", _raise)

    with pytest.raises(OSError) as exc_info:
        validate_library_root(tmp_path)

    assert isinstance(exc_info.value, OSError)
    assert exc_info.value.errno == errno.EIO
