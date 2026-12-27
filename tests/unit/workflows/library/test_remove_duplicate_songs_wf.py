"""Removing duplicate copies never takes the kept file with it, on real files."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nomarr.workflows.library import remove_duplicate_songs_wf as wf


class _Library:
    def __init__(self, paths: dict[str, Path], *, record_fails: bool = False) -> None:
        self.paths = paths
        self.removed: list[str] = []
        self.record_fails = record_fails

        # What the last scan saw of each file: size and modified time, taken when the library is made.
        self.records = {name: self._record(path) for name, path in paths.items()}

    @staticmethod
    def _record(path: Path) -> Any:
        try:
            stat = path.stat()
        except OSError:
            return SimpleNamespace(path=str(path), file_size=0, modified_time=0)
        return SimpleNamespace(path=str(path), file_size=stat.st_size, modified_time=int(stat.st_mtime * 1000))

    def get_song(self, identity: str) -> Any:
        return self.records.get(identity)

    def remove_song(self, removal: Any) -> bool:
        if self.record_fails:
            raise RuntimeError("database went away")
        self.removed.append(removal.song_identity)
        return True


@pytest.fixture
def library(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "music"
    root.mkdir()
    (root / "keep.flac").write_bytes(b"kept")
    (root / "copy.mp3").write_bytes(b"copy")
    monkeypatch.setattr(
        wf,
        "build_library_path_from_input",
        lambda raw, _db: SimpleNamespace(is_valid=lambda: Path(raw).resolve().is_relative_to(root)),
    )
    return root


class _Seasonal:
    def __init__(self, *, fails: bool = False, between: Any = None) -> None:
        self.carried: list[tuple[Any, list[Any]]] = []
        self.fails = fails
        self.between = between  # runs after the first checks and before any delete

    def carry_decision(self, keep: Any, copies: list[Any]) -> bool:
        if self.between is not None:
            self.between()
        if self.fails:
            raise RuntimeError("database went away")
        self.carried.append((keep, list(copies)))
        return True


@pytest.fixture(autouse=True)
def lidarr_told(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    told: list[str] = []
    monkeypatch.setattr(wf, "note_converted_file", lambda _db, path: told.append(path))
    return told


def _run(
    paths: dict[str, Path],
    doomed: list[str],
    *,
    seasonal: _Seasonal | None = None,
    changed_since_scan: Any = None,
    **kw: Any,
) -> tuple[Any, _Library]:
    lib = _Library(paths, **kw)
    if changed_since_scan is not None:
        changed_since_scan()
    db: Any = SimpleNamespace(library=lib, seasonal=seasonal or _Seasonal())
    return wf.remove_duplicate_songs_workflow(db, "keep", doomed), lib  # type: ignore[arg-type]


@pytest.mark.spec("20261224-111039-removing-duplicates-never-deletes-the-last-copy")
@pytest.mark.proves("Removing duplicates never deletes the last copy")
@pytest.mark.unit
def test_a_link_to_the_kept_file_is_not_deleted_through(library: Path) -> None:
    (library / "link.flac").symlink_to(library / "keep.flac")

    result, lib = _run({"keep": library / "keep.flac", "link": library / "link.flac"}, ["link"])

    assert result.removed == 0
    assert "link" in result.failed[0][1]
    assert (library / "keep.flac").read_bytes() == b"kept"
    assert lib.removed == []


@pytest.mark.spec("20261224-111039-removing-duplicates-never-deletes-the-last-copy")
@pytest.mark.proves("Removing duplicates never deletes the last copy")
@pytest.mark.unit
def test_a_hard_link_of_the_kept_file_is_not_removed(library: Path) -> None:
    os.link(library / "keep.flac", library / "same.flac")

    result, _lib = _run({"keep": library / "keep.flac", "same": library / "same.flac"}, ["same"])

    assert result.removed == 0
    assert (library / "same.flac").exists()


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
@pytest.mark.unit
def test_a_copy_outside_the_library_is_not_deleted(library: Path, tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere.mp3"
    outside.write_bytes(b"x")

    result, _lib = _run({"keep": library / "keep.flac", "out": outside}, ["out"])

    assert result.removed == 0
    assert outside.exists()


@pytest.mark.spec("20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song")
@pytest.mark.proves("When passing it on fails, that is reported and no file is deleted.")
@pytest.mark.unit
def test_a_mark_that_cannot_be_carried_is_reported_and_no_file_is_deleted(library: Path) -> None:
    (library / "copy2.mp3").write_bytes(b"copy2")

    result, lib = _run(
        {"keep": library / "keep.flac", "copy": library / "copy.mp3", "copy2": library / "copy2.mp3"},
        ["copy", "copy2"],
        seasonal=_Seasonal(fails=True),
    )

    assert result.removed == 0
    assert [path for path, _why in result.failed] == [str(library / "copy.mp3"), str(library / "copy2.mp3")]
    assert all("season mark" in why for _path, why in result.failed)
    assert (library / "copy.mp3").exists() and (library / "copy2.mp3").exists()
    assert lib.removed == []


@pytest.mark.spec("20261224-131634-lidarr-hears-about-every-file-a-conversion-or-a-removal-of-duplicates-ch")
@pytest.mark.proves("every duplicate removed under a folder Lidarr manages is reported")
@pytest.mark.unit
def test_lidarr_is_told_about_each_file_that_is_really_gone(library: Path, lidarr_told: list[str]) -> None:
    (library / "gone.mp3").write_bytes(b"x")
    (library / "gone.mp3").unlink()

    result, _lib = _run(
        {
            "keep": library / "keep.flac",
            "copy": library / "copy.mp3",
            "gone": library / "gone.mp3",
        },
        ["copy", "gone"],
    )

    assert result.removed == 1
    assert lidarr_told == [str(library / "copy.mp3")]


@pytest.mark.spec("20261224-111039-removing-duplicates-never-deletes-the-last-copy")
@pytest.mark.proves("A duplicate is deleted only while the kept file still exists;")
@pytest.mark.unit
def test_the_kept_file_going_away_midway_stops_further_deletes(
    library: Path, lidarr_told: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second removal that deleted the kept file must not let this one delete the last other copy."""
    (library / "copy2.mp3").write_bytes(b"copy two")
    paths = {"keep": library / "keep.flac", "copy": library / "copy.mp3", "copy2": library / "copy2.mp3"}

    def another_removal_takes_the_kept_file(_db: Any, _path: str) -> None:
        lidarr_told.append(_path)
        (library / "keep.flac").unlink()

    monkeypatch.setattr(wf, "note_converted_file", another_removal_takes_the_kept_file)

    result, _ = _run(paths, ["copy", "copy2"])

    assert result.removed == 1
    assert (library / "copy2.mp3").exists()
    assert "file to keep" in result.failed[0][1]


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves(
    "the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings"
)
@pytest.mark.unit
def test_a_delete_error_reaches_the_client_as_a_fixed_sentence(library: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(self: Path, *_a: Any, **_k: Any) -> None:
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "unlink", refuse)

    result, _ = _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"])

    assert result.removed == 0
    assert "Errno" not in result.failed[0][1]
    assert str(library) not in result.failed[0][1]


def _replace(path: Path, content: bytes, *, same_time: bool = False) -> None:
    """Another recording under the same name, as when Lidarr swaps a file after the scan."""
    old = path.stat()
    swap = path.with_name("swap.tmp")
    swap.write_bytes(content)
    os.utime(swap, ns=(old.st_atime_ns, old.st_mtime_ns if same_time else old.st_mtime_ns + 5 * 10**9))
    os.replace(swap, path)


@pytest.mark.spec("20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence")
@pytest.mark.proves("a changed copy is not deleted, and when the kept file changed nothing is")
@pytest.mark.unit
def test_a_copy_replaced_since_the_scan_is_not_deleted_and_the_others_go_on(library: Path) -> None:
    (library / "copy2.mp3").write_bytes(b"copy two")
    paths = {"keep": library / "keep.flac", "copy": library / "copy.mp3", "copy2": library / "copy2.mp3"}

    result, lib = _run(
        paths, ["copy", "copy2"], changed_since_scan=lambda: _replace(library / "copy.mp3", b"another recording")
    )

    assert (library / "copy.mp3").read_bytes() == b"another recording"
    assert not (library / "copy2.mp3").exists()
    assert result.removed == 1
    assert result.failed == ((str(library / "copy.mp3"), wf._COPY_CHANGED),)
    assert lib.removed == ["copy2"]


@pytest.mark.spec("20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence")
@pytest.mark.proves("a changed copy is not deleted, and when the kept file changed nothing is")
@pytest.mark.unit
def test_a_kept_file_replaced_since_the_scan_deletes_nothing(library: Path) -> None:
    paths = {"keep": library / "keep.flac", "copy": library / "copy.mp3"}

    with pytest.raises(ValueError, match="file to keep changed since the last scan"):
        _run(paths, ["copy"], changed_since_scan=lambda: _replace(library / "keep.flac", b"another recording"))

    assert (library / "copy.mp3").read_bytes() == b"copy"


@pytest.mark.spec("20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence")
@pytest.mark.proves("Both are checked again right before each deletion.")
@pytest.mark.unit
@pytest.mark.parametrize("replaced", ["copy.mp3", "keep.flac"])
@pytest.mark.parametrize("content", [b"another recording", b"same"], ids=["other-size-and-time", "same-size-and-time"])
def test_a_file_replaced_after_the_first_check_deletes_nothing(library: Path, replaced: str, content: bytes) -> None:
    # "same" is as long as both files and gets the time of the one it replaces.
    paths = {"keep": library / "keep.flac", "copy": library / "copy.mp3"}
    seasonal = _Seasonal(between=lambda: _replace(library / replaced, content, same_time=content == b"same"))

    result, lib = _run(paths, ["copy"], seasonal=seasonal)

    assert (library / replaced).read_bytes() == content
    assert (library / "copy.mp3").exists()
    assert result.removed == 0
    reason = (
        wf._COPY_CHANGED
        if replaced == "copy.mp3"
        else "the file to keep changed or went away; nothing more was deleted"
    )
    assert result.failed == ((str(library / "copy.mp3"), reason),)
    assert lib.removed == []


@pytest.mark.spec("20261225-230712-a-file-that-changed-since-the-scan-is-not-deleted-on-old-evidence")
@pytest.mark.proves("Both are checked again right before each deletion.")
@pytest.mark.unit
def test_a_kept_file_replaced_after_the_first_check_stops_every_delete(library: Path) -> None:
    paths = {"keep": library / "keep.flac", "copy": library / "copy.mp3"}
    seasonal = _Seasonal(between=lambda: _replace(library / "keep.flac", b"another recording"))

    result, lib = _run(paths, ["copy"], seasonal=seasonal)

    assert (library / "copy.mp3").exists()
    assert result.removed == 0
    assert "file to keep changed" in result.failed[0][1]
    assert lib.removed == []
