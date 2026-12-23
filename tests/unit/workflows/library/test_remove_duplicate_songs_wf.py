"""Removing duplicate copies never takes the kept file with it, on real files.

"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nomarr.workflows.library import remove_duplicate_songs_wf as wf

REMOVAL = "20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t"


class _Library:
    def __init__(self, paths: dict[str, Path], *, record_fails: bool = False) -> None:
        self.paths = paths
        self.removed: list[str] = []
        self.record_fails = record_fails

    def get_song(self, identity: str) -> Any:
        path = self.paths.get(identity)
        return SimpleNamespace(path=str(path)) if path is not None else None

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
    def __init__(self, *, fails: bool = False) -> None:
        self.carried: list[tuple[Any, list[Any]]] = []
        self.fails = fails

    def carry_decision(self, keep: Any, copies: list[Any]) -> bool:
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
    paths: dict[str, Path], doomed: list[str], *, seasonal: _Seasonal | None = None, **kw: Any
) -> tuple[Any, _Library]:
    lib = _Library(paths, **kw)
    db: Any = SimpleNamespace(library=lib, seasonal=seasonal or _Seasonal())
    return wf.remove_duplicate_songs_workflow(db, "keep", doomed), lib  # type: ignore[arg-type]


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_the_named_copy_goes_and_the_kept_file_stays(library: Path) -> None:
    result, lib = _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"])

    assert (result.removed, result.failed) == (1, ())
    assert not (library / "copy.mp3").exists()
    assert (library / "keep.flac").read_bytes() == b"kept"
    assert lib.removed == ["copy"]


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_a_link_to_the_kept_file_is_not_deleted_through(library: Path) -> None:
    (library / "link.flac").symlink_to(library / "keep.flac")

    result, lib = _run({"keep": library / "keep.flac", "link": library / "link.flac"}, ["link"])

    assert result.removed == 0
    assert "link" in result.failed[0][1]
    assert (library / "keep.flac").read_bytes() == b"kept"
    assert lib.removed == []


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_a_hard_link_of_the_kept_file_is_not_removed(library: Path) -> None:
    os.link(library / "keep.flac", library / "same.flac")

    result, _lib = _run({"keep": library / "keep.flac", "same": library / "same.flac"}, ["same"])

    assert result.removed == 0
    assert (library / "same.flac").exists()


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_nothing_is_removed_when_the_kept_file_is_gone(library: Path) -> None:
    (library / "keep.flac").unlink()

    with pytest.raises(ValueError, match="file to keep"):
        _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"])
    assert (library / "copy.mp3").exists()


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_a_copy_already_gone_is_reported_not_counted(library: Path) -> None:
    (library / "copy.mp3").unlink()

    result, lib = _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"])

    assert result.removed == 0
    assert "already gone" in result.failed[0][1]
    assert lib.removed == []


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_a_copy_outside_the_library_is_not_deleted(library: Path, tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere.mp3"
    outside.write_bytes(b"x")

    result, _lib = _run({"keep": library / "keep.flac", "out": outside}, ["out"])

    assert result.removed == 0
    assert outside.exists()


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_a_record_that_cannot_be_removed_is_reported_and_the_rest_go_on(library: Path) -> None:
    (library / "copy2.mp3").write_bytes(b"copy2")

    result, _lib = _run(
        {"keep": library / "keep.flac", "copy": library / "copy.mp3", "copy2": library / "copy2.mp3"},
        ["copy", "copy2"],
        record_fails=True,
    )

    assert result.removed == 0
    assert [why for _path, why in result.failed] == [
        "the file was deleted but its record stays until the next scan"
    ] * 2


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_the_season_mark_is_carried_for_the_copies_that_are_removed_only(library: Path) -> None:
    (library / "link.flac").symlink_to(library / "keep.flac")
    seasonal = _Seasonal()

    result, _lib = _run(
        {"keep": library / "keep.flac", "copy": library / "copy.mp3", "link": library / "link.flac"},
        ["copy", "link"],
        seasonal=seasonal,
    )

    assert result.removed == 1
    assert seasonal.carried == [("keep", ["copy"])]


@pytest.mark.spec(REMOVAL)
@pytest.mark.unit
def test_no_mark_is_carried_when_the_kept_file_fails_its_check(library: Path) -> None:
    (library / "keep.flac").unlink()
    seasonal = _Seasonal()

    with pytest.raises(ValueError, match="file to keep"):
        _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"], seasonal=seasonal)
    assert seasonal.carried == []


@pytest.mark.spec(REMOVAL)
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


@pytest.mark.spec(REMOVAL)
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


@pytest.mark.spec(REMOVAL)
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


@pytest.mark.spec("20261221-073411-filesystem-failures-map-to-a-client-safe-status-per-kind-with-a-generic-")
@pytest.mark.unit
def test_a_delete_error_reaches_the_client_as_a_fixed_sentence(library: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(self: Path, *_a: Any, **_k: Any) -> None:
        raise PermissionError(13, "Permission denied", str(self))

    monkeypatch.setattr(Path, "unlink", refuse)

    result, _ = _run({"keep": library / "keep.flac", "copy": library / "copy.mp3"}, ["copy"])

    assert result.removed == 0
    assert "Errno" not in result.failed[0][1]
    assert str(library) not in result.failed[0][1]
