"""Tests for safe_write_comp - atomic tag writing with audio sanity verification."""

from __future__ import annotations

import errno
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from nomarr.components.library.work_dir_comp import work_dir
from nomarr.components.tagging import safe_write_comp
from nomarr.components.tagging.safe_write_comp import (
    _AudioProperties,
    safe_write_tags,
)
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.helpers.files_helper import AUDIO_EXTENSIONS, is_audio_file

pytestmark = [pytest.mark.unit]

_GOOD_PROPS = _AudioProperties(duration=180.0, sample_rate=44100, channels=2)

_FIXTURE_DIR = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"

_OLD_BYTES = b"old original bytes"
_NEW_BYTES = b"new written bytes"


def _make_library_path(path: Path) -> LibraryPath:
    return LibraryPath(relative=path.name, absolute=path, library_id="test_lib", status="valid")


def _write_new_bytes(temp_path: Path) -> None:
    Path(temp_path).write_bytes(_NEW_BYTES)


def _force_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(safe_write_comp, "_supports_hardlinks", lambda *_a, **_k: False)


def _force_hardlink(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(safe_write_comp, "_supports_hardlinks", lambda *_a, **_k: True)


def _stub_probe(monkeypatch: pytest.MonkeyPatch, *, fail_after_original: bool = False) -> None:
    calls = {"count": 0}

    def probe(_path: Path) -> _AudioProperties:
        calls["count"] += 1
        if fail_after_original and calls["count"] >= 2:
            raise OSError(errno.EIO, "probe failed")
        return _GOOD_PROPS

    monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", probe)


def _leftover_names(base: Path, suffix: str) -> list[str]:
    """Names of files in ``base`` (and its ``.ignore`` temp folder) ending in ``suffix``."""
    names = [p.name for p in base.iterdir() if p.name.endswith(suffix)]
    ignore = base / ".ignore"
    if ignore.is_dir():
        names += [p.name for p in ignore.iterdir() if p.name.endswith(suffix)]
    return names


def _replace_right_after(monkeypatch: pytest.MonkeyPatch, original: Path, content: bytes) -> None:
    """Another program puts *content* at *original* as soon as Nomarr has put its own file there."""
    real_replace = os.replace

    def replace_twice(src: object, dst: object, *args: object, **kwargs: object) -> None:
        real_replace(src, dst, *args, **kwargs)
        if os.fspath(dst) == os.fspath(original):
            swap = original.with_name("swap.tmp")
            swap.write_bytes(content)
            real_replace(swap, original)

    monkeypatch.setattr(safe_write_comp.os, "replace", replace_twice)


class TestSafeWriteVerification:
    """Tests that audio property sanity check is always performed."""

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("The copy is probed for duration within one second, sample rate and channel count")
    def test_duration_mismatch_returns_failure(self, tmp_path: Path) -> None:
        """Returns failure when duration differs beyond tolerance after write."""
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(b"fake audio content")

        library_path = LibraryPath(
            relative="test.mp3",
            absolute=test_file,
            library_id="test_lib",
            status="valid",
        )

        def mock_write_fn(temp_path: Path) -> None:
            temp_path.touch()

        truncated_props = _AudioProperties(duration=10.0, sample_rate=44100, channels=2)

        with patch("nomarr.components.tagging.safe_write_comp._probe_audio_properties") as mock_probe:
            mock_probe.side_effect = [_GOOD_PROPS, truncated_props]

            mtime_ms = int(test_file.stat().st_mtime * 1000)
            result = safe_write_tags(
                library_path, tmp_path, mock_write_fn, mtime_ms, library_path.absolute.stat().st_size
            )

            assert result.success is False
            assert result.outcome == "audio_sanity_failed"
            assert result.fs_fact is None

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("The copy is probed for duration within one second, sample rate and channel count")
    def test_sample_rate_mismatch_returns_failure(self, tmp_path: Path) -> None:
        """Returns failure when sample rate changes after write."""
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(b"fake audio content")

        library_path = LibraryPath(
            relative="test.mp3",
            absolute=test_file,
            library_id="test_lib",
            status="valid",
        )

        def mock_write_fn(temp_path: Path) -> None:
            temp_path.touch()

        wrong_sr_props = _AudioProperties(duration=180.0, sample_rate=22050, channels=2)

        with patch("nomarr.components.tagging.safe_write_comp._probe_audio_properties") as mock_probe:
            mock_probe.side_effect = [_GOOD_PROPS, wrong_sr_props]

            mtime_ms = int(test_file.stat().st_mtime * 1000)
            result = safe_write_tags(
                library_path, tmp_path, mock_write_fn, mtime_ms, library_path.absolute.stat().st_size
            )

            assert result.success is False
            assert result.outcome == "audio_sanity_failed"
            assert result.fs_fact is None

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("The copy is probed for duration within one second, sample rate and channel count")
    def test_channels_mismatch_returns_failure(self, tmp_path: Path) -> None:
        """Returns failure when the channel count changes after write."""
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(_OLD_BYTES)

        library_path = LibraryPath(
            relative="test.mp3",
            absolute=test_file,
            library_id="test_lib",
            status="valid",
        )

        def mock_write_fn(temp_path: Path) -> None:
            temp_path.touch()

        wrong_channels_props = _AudioProperties(duration=180.0, sample_rate=44100, channels=1)

        with patch("nomarr.components.tagging.safe_write_comp._probe_audio_properties") as mock_probe:
            mock_probe.side_effect = [_GOOD_PROPS, wrong_channels_props]

            mtime_ms = int(test_file.stat().st_mtime * 1000)
            result = safe_write_tags(
                library_path, tmp_path, mock_write_fn, mtime_ms, library_path.absolute.stat().st_size
            )

            assert result.success is False
            assert result.outcome == "audio_sanity_failed"
            assert result.fs_fact is None
            assert test_file.read_bytes() == _OLD_BYTES

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    def test_probe_failure_on_original_returns_failure(self, tmp_path: Path) -> None:
        """Returns failure when the original file cannot be probed."""
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(b"not a real audio file")

        library_path = LibraryPath(
            relative="test.mp3",
            absolute=test_file,
            library_id="test_lib",
            status="valid",
        )

        with patch(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            side_effect=RuntimeError("mutagen could not read audio file"),
        ):
            mtime_ms = int(test_file.stat().st_mtime * 1000)
            result = safe_write_tags(
                library_path, tmp_path, lambda _: None, mtime_ms, library_path.absolute.stat().st_size
            )

            assert result.success is False
            assert result.outcome == "probe_unsupported"
            assert result.fs_fact is None

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    def test_original_probe_oserror_returns_probe_failed_transient(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """An ``OSError`` probing the ORIGINAL file is the transient-probe branch.

        The sibling RuntimeError test pins the ``probe_unsupported`` arm; this pins the
        separate ``except OSError`` arm, which the helper ``_stub_probe`` only reaches on
        the post-write probe — never on the original probe.
        """
        target = tmp_path / "song.mp3"
        target.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(target)
        probes: list[Path] = []

        def boom_probe(path: Path) -> _AudioProperties:
            probes.append(path)
            raise OSError(errno.EIO, "probe io failed")

        monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", boom_probe)

        mtime_ms = int(target.stat().st_mtime * 1000)
        result = safe_write_tags(library_path, tmp_path, lambda _: None, mtime_ms, library_path.absolute.stat().st_size)

        assert probes == [target]
        assert result.success is False
        assert result.outcome == "probe_failed_transient"
        assert result.fs_fact is None
        assert target.read_bytes() == _OLD_BYTES
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []
        assert _leftover_names(tmp_path, ".nomarr-bak") == []


class TestSafeWritePreflightClassification:
    """Pre-write ``OSError`` sites are classified into the structured fact."""

    @pytest.mark.spec("20261222-023510-an-oserror-is-classified-by-errno-alone")
    @pytest.mark.proves('stale handles and dead hosts are "storage unavailable"')
    def test_preflight_stat_stale_is_classified(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A stale-mount pre-flight ``os.stat`` failure is a classified storage_unavailable."""
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        real_stat = os.stat

        def fake_stat(path: object, *args: object, **kwargs: object) -> os.stat_result:
            if os.fspath(path) == os.fspath(original):
                raise OSError(errno.ESTALE, "stale file handle")
            return real_stat(path, *args, **kwargs)

        with monkeypatch.context() as scoped:
            scoped.setattr(safe_write_comp.os, "stat", fake_stat)
            result = safe_write_tags(library_path, tmp_path, _write_new_bytes, 0, 0)

        assert result.success is False
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "storage_unavailable"
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES

    @pytest.mark.spec("20261222-023510-an-oserror-is-classified-by-errno-alone")
    @pytest.mark.proves("errors are classified by errno alone")
    def test_temp_folder_mkdir_permission_is_classified(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A ``_get_temp_folder`` ``mkdir`` EACCES is a classified permission_denied."""
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        real_stat = os.stat
        mtime_ms = int(real_stat(original).st_mtime * 1000)
        monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", lambda _p: _GOOD_PROPS)

        def boom_mkdir(_self: Path, *_a: object, **_k: object) -> None:
            raise OSError(errno.EACCES, "mkdir denied")

        with monkeypatch.context() as scoped:
            scoped.setattr(Path, "mkdir", boom_mkdir)
            result = safe_write_tags(
                library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
            )

        assert result.success is False
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "permission_denied"
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES


class TestSafeWriteFallbackAtomicity:
    """The fallback path never loses the original at any mutation boundary."""

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.parametrize(
        "boundary",
        ["shutil_copy2", "write_fn", "post_write_probe", "os_replace"],
    )
    def test_failure_never_loses_original(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        boundary: str,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_fallback(monkeypatch)
        _stub_probe(monkeypatch, fail_after_original=boundary == "post_write_probe")
        write_fn = _write_new_bytes

        if boundary == "shutil_copy2":

            def boom_copy(*_a: object, **_k: object) -> None:
                raise OSError(errno.EIO, "copy failed")

            monkeypatch.setattr(safe_write_comp.shutil, "copy2", boom_copy)
        elif boundary == "write_fn":

            def boom_write(_temp: Path) -> None:
                raise OSError(errno.EIO, "write failed")

            write_fn = boom_write
        elif boundary == "os_replace":

            def boom_replace(*_a: object, **_k: object) -> None:
                raise OSError(errno.EACCES, "replace failed")

            monkeypatch.setattr(safe_write_comp.os, "replace", boom_replace)

        result = safe_write_tags(library_path, tmp_path, write_fn, mtime_ms, library_path.absolute.stat().st_size)

        assert result.success is False
        assert original.exists()
        assert original.read_bytes() in {_OLD_BYTES, _NEW_BYTES}
        assert original.read_bytes() == _OLD_BYTES
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("swapped in with an atomic rename")
    def test_success_replaces_original_and_cleans_temp(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_fallback(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        assert original.exists()
        assert original.read_bytes() == _NEW_BYTES
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []

    @pytest.mark.spec("20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i")
    @pytest.mark.proves("The size and time stored for a file Nomarr wrote are those of the file it put in place")
    @pytest.mark.parametrize("hardlinks", [True, False], ids=["hardlink", "fallback"])
    def test_a_file_put_over_the_written_one_at_once_is_not_reported_as_nomarrs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hardlinks: bool
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        before = original.stat()
        (_force_hardlink if hardlinks else _force_fallback)(monkeypatch)
        _stub_probe(monkeypatch)
        _replace_right_after(monkeypatch, original, b"another program's longer recording")

        def write(temp: Path) -> None:
            temp.write_bytes(_NEW_BYTES)
            os.utime(temp, ns=(10**18, 10**18))

        result = safe_write_tags(library_path, tmp_path, write, int(before.st_mtime * 1000), before.st_size)

        assert result.success is True
        assert (result.new_size, result.new_mtime_ms) == (len(_NEW_BYTES), 10**12)
        assert original.stat().st_size != result.new_size  # so the next scan sees a changed file

    @pytest.mark.spec("20261227-060411-a-temporary-file-s-name-does-not-contain-the-song-s-name")
    @pytest.mark.proves("A song with such a name can be tagged and converted like any other.")
    @pytest.mark.parametrize("hardlinks", [True, False], ids=["hardlink", "fallback"])
    @pytest.mark.parametrize("beside", [True, False], ids=["beside-the-song", "work-folder"])
    @pytest.mark.parametrize("name", ["x" * 251 + ".mp3", "\u00e9" * 125 + ".mp3"], ids=["ascii", "multibyte"])
    def test_a_song_with_the_longest_name_allowed_can_be_written(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hardlinks: bool, beside: bool, name: str
    ) -> None:
        original = tmp_path / name
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        (_force_hardlink if hardlinks else _force_fallback)(monkeypatch)
        _stub_probe(monkeypatch)
        if beside:  # as for a song folder on another filesystem than the library root
            monkeypatch.setattr("nomarr.components.library.work_dir_comp.same_device", lambda *_a: False)
        stat = original.stat()

        result = safe_write_tags(library_path, tmp_path, _write_new_bytes, int(stat.st_mtime * 1000), stat.st_size)

        assert result.success is True
        assert original.read_bytes() == _NEW_BYTES


class TestSafeWriteHardlinkAtomicity:
    """The hardlink path never leaves the original absent at any mutation boundary."""

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.parametrize(
        "boundary",
        [
            "shutil_copy2",
            "write_fn",
            "post_write_probe",
            "os_link",
            "os_replace",
            "backup_unlink",
        ],
    )
    def test_original_never_lost(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        boundary: str,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch, fail_after_original=boundary == "post_write_probe")
        write_fn = _write_new_bytes

        if boundary == "shutil_copy2":

            def boom_copy(*_a: object, **_k: object) -> None:
                raise OSError(errno.EIO, "copy failed")

            monkeypatch.setattr(safe_write_comp.shutil, "copy2", boom_copy)
        elif boundary == "write_fn":

            def boom_write(_temp: Path) -> None:
                raise OSError(errno.EIO, "write failed")

            write_fn = boom_write
        elif boundary == "os_link":

            def boom_link(*_a: object, **_k: object) -> None:
                raise OSError(errno.EPERM, "link denied")

            monkeypatch.setattr(safe_write_comp.os, "link", boom_link)
        elif boundary == "os_replace":

            def boom_replace(*_a: object, **_k: object) -> None:
                raise OSError(errno.EACCES, "replace failed")

            monkeypatch.setattr(safe_write_comp.os, "replace", boom_replace)
        elif boundary == "backup_unlink":
            real_unlink = Path.unlink

            def fake_unlink(self: Path, *args: object, **kwargs: object) -> None:
                if self.name.endswith(".nomarr-bak"):
                    raise OSError(errno.EACCES, "unlink denied")
                real_unlink(self, *args, **kwargs)

            monkeypatch.setattr(Path, "unlink", fake_unlink)
        result = safe_write_tags(library_path, tmp_path, write_fn, mtime_ms, library_path.absolute.stat().st_size)

        assert original.exists(), f"original must never be absent at boundary {boundary}"
        assert original.read_bytes() in {_OLD_BYTES, _NEW_BYTES}

        if boundary == "os_link":
            assert result.success is False
            assert result.fs_fact is not None
            assert result.fs_fact.kind == "permission_denied"
            assert _leftover_names(tmp_path, ".nomarr-bak") == []
        elif boundary == "os_replace":
            assert result.success is False
            assert original.read_bytes() == _OLD_BYTES
            assert _leftover_names(tmp_path, ".nomarr-bak") == []
        elif boundary == "backup_unlink":
            assert result.success is True
            assert result.fs_fact is not None
            assert original.read_bytes() == _NEW_BYTES
        else:
            assert result.success is False
            assert result.fs_fact is not None

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("swapped in with an atomic rename")
    def test_success_replaces_original_and_cleans_backup(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        assert original.exists()
        assert original.read_bytes() == _NEW_BYTES
        assert _leftover_names(tmp_path, ".nomarr-bak") == []

    @pytest.mark.spec("20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner")
    @pytest.mark.proves("existing ones are kept")
    def test_original_vanished_after_backup_link_preserves_backup(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """C3: the "original vanished after backup link" guard preserves the same-call backup.

        The guard aborts before ``os.replace``; the backup link created by this call stays in
        place (Q6b: never auto-restore/auto-delete), the temp is cleaned, and no ``OSError``
        escapes even though ``os.link`` removed the original.
        """
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)
        real_link = os.link
        created: list[Path] = []

        def link_then_remove_original(src: object, dst: object, *args: object, **kwargs: object) -> None:
            real_link(src, dst, *args, **kwargs)
            dst_path = Path(os.fspath(dst))
            if dst_path.name.endswith(".nomarr-bak"):
                created.append(dst_path)
                Path(os.fspath(src)).unlink()

        with monkeypatch.context() as scoped:
            scoped.setattr(safe_write_comp.os, "link", link_then_remove_original)
            result = safe_write_tags(
                library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
            )

        assert result.success is False
        assert result.outcome == "write_failed"
        assert result.fs_fact is None
        assert created, "expected the same-call backup link to be created before the guard"
        backup = created[0]
        assert backup.exists()
        assert backup.read_bytes() == _OLD_BYTES
        assert not original.exists()
        # Only the backup and the note naming its original are left, in the work folder, never beside the song.
        note = backup.with_name(f"{backup.name}-note")
        assert {p for p in work_dir(tmp_path).rglob("*") if p.is_file()} == {backup, note}
        assert note.read_text() == original.relative_to(tmp_path).as_posix()
        assert backup.is_relative_to(work_dir(tmp_path))
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []


class TestSafeWriteStaleBackupProvenance:
    """Q6b: provenance-uncertain backups and temps are preserved, never restored/overwritten."""

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("A backup or temporary file that already exists is never overwritten")
    def test_pre_existing_bak_files_are_preserved(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        user_bak = tmp_path / "song.mp3.bak"
        user_bak.write_bytes(b"user backup")
        orphan_bak = tmp_path / ".song.mp3.deadbeef.nomarr-bak"
        orphan_bak.write_bytes(b"orphan backup")
        stale_temp = tmp_path / ".song.mp3.cafe.nomarr-tmp"
        stale_temp.write_bytes(b"stale temp")
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        assert user_bak.exists()
        assert user_bak.read_bytes() == b"user backup"
        assert orphan_bak.exists()
        assert orphan_bak.read_bytes() == b"orphan backup"
        assert stale_temp.exists()
        assert stale_temp.read_bytes() == b"stale temp"

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("A backup or temporary file that already exists is never overwritten; the write fails instead.")
    def test_same_call_backup_collision_is_preserve_and_report(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        monkeypatch.setattr(safe_write_comp.uuid, "uuid4", lambda: SimpleNamespace(hex="deadbeef"))
        exact_backup = work_dir(tmp_path) / "bak" / "deadbeef.nomarr-bak"
        exact_backup.parent.mkdir(parents=True)
        exact_backup.write_bytes(b"pre-existing backup")
        library_path = _make_library_path(original)
        real_stat = os.stat
        mtime_ms = int(real_stat(original).st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is False
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "wrong_resource_type"
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES
        assert exact_backup.exists()
        assert exact_backup.read_bytes() == b"pre-existing backup"

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("A backup or temporary file that already exists is never overwritten")
    def test_crash_leftover_is_not_renamed_over_original(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        leftover = tmp_path / ".song.mp3.deadbeef.nomarr-bak"
        leftover.write_bytes(b"crash leftover")
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        assert original.exists()
        assert original.read_bytes() == _NEW_BYTES
        assert leftover.exists()
        assert leftover.read_bytes() == b"crash leftover"

        # A copy an earlier write of the same song left in the work folder: the next write takes another name.
        used: list[Path] = []

        def write_and_note(temp_path: Path) -> None:
            used.append(temp_path)
            _write_new_bytes(temp_path)

        for _write in range(2):
            stat = original.stat()
            assert safe_write_tags(
                library_path, tmp_path, write_and_note, int(stat.st_mtime * 1000), stat.st_size
            ).success
            if len(used) == 1:
                used[0].write_bytes(b"left by a crash")
        assert used[1] != used[0]
        assert used[0].read_bytes() == b"left by a crash"


class TestSafeWriteBackupNameNonAudio:
    """Backup and temp names are non-audio so the scanner cannot upsert them as Songs."""

    @pytest.mark.spec("20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner")
    @pytest.mark.proves("use names the scanner does not ingest")
    def test_hardlink_backup_name_is_non_audio(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        link_targets: list[Path] = []
        real_link = os.link

        def spy_link(src: object, dst: object, *args: object, **kwargs: object) -> None:
            link_targets.append(Path(os.fspath(dst)))
            real_link(src, dst, *args, **kwargs)

        _force_hardlink(monkeypatch)
        _stub_probe(monkeypatch)
        monkeypatch.setattr(safe_write_comp.os, "link", spy_link)

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        backup_names = [p.name for p in link_targets if p.name.endswith(".nomarr-bak")]
        assert backup_names, f"expected an os.link target ending .nomarr-bak, saw {link_targets}"
        backup_name = backup_names[0]
        assert is_audio_file(backup_name) is False
        assert Path(backup_name).suffix.lower() not in AUDIO_EXTENSIONS

    @pytest.mark.spec("20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner")
    @pytest.mark.proves("use names the scanner does not ingest")
    def test_fallback_temp_name_is_non_audio(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        recorded: list[Path] = []

        def recording_write_fn(temp_path: Path) -> None:
            recorded.append(Path(temp_path))
            Path(temp_path).write_bytes(_NEW_BYTES)

        _force_fallback(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, recording_write_fn, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is True
        assert len(recorded) == 1
        temp_name = recorded[0].name
        assert temp_name.endswith(".nomarr-tmp")
        assert is_audio_file(temp_name) is False
        assert Path(temp_name).suffix.lower() not in AUDIO_EXTENSIONS


class TestSafeWriteFallbackSanityFailure:
    """D-E: the fallback sanity-check failure preserves the original and cleans the temp."""

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("The copy is probed for duration within one second, sample rate and channel count")
    def test_fallback_audio_sanity_failure_preserves_original_and_cleans_temp(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A mismatched after-probe fails the write, leaves the original, and removes the temp.

        The explicit ``unlink`` was removed from this branch; cleanup must still happen via the
        ``finally`` block.
        """
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        _force_fallback(monkeypatch)
        truncated_props = _AudioProperties(duration=10.0, sample_rate=44100, channels=2)
        probes = iter([_GOOD_PROPS, truncated_props])
        monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", lambda _p: next(probes))

        result = safe_write_tags(
            library_path, tmp_path, _write_new_bytes, mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is False
        assert result.outcome == "audio_sanity_failed"
        assert result.fs_fact is None
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []


class TestSafeWriteNonOSErrorContainment:
    """A non-``OSError`` from ``write_fn`` is contained, never escapes ``safe_write_tags``."""

    @staticmethod
    def _leftover_artifacts(base: Path) -> list[str]:
        names = _leftover_names(base, ".nomarr-tmp") + _leftover_names(base, ".nomarr-bak")
        names += [p.name for p in work_dir(base).rglob("*") if p.is_file()]
        return names

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.parametrize("strategy", ["hardlink", "fallback"])
    def test_non_oserror_from_write_fn_is_contained(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        strategy: str,
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        mtime_ms = int(original.stat().st_mtime * 1000)
        if strategy == "hardlink":
            _force_hardlink(monkeypatch)
        else:
            _force_fallback(monkeypatch)
        _stub_probe(monkeypatch)

        def boom_write(_temp: Path) -> None:
            raise RuntimeError("boom")

        result = safe_write_tags(library_path, tmp_path, boom_write, mtime_ms, library_path.absolute.stat().st_size)

        assert result.success is False
        assert result.outcome == "write_failed"
        assert result.fs_fact is None
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES
        assert self._leftover_artifacts(tmp_path) == []


class TestSafeWriteMtimeGuard:
    """DD v0.6 section 8.6: the mtime guard aborts a write when the file changed since the caller read it."""

    @pytest.mark.spec("20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan")
    @pytest.mark.proves("The write stops when the original changed since the caller read it.")
    def test_stale_expected_mtime_aborts_write(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A stale ``expected_mtime_ms`` aborts before any probe or write, leaving the original intact."""
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        library_path = _make_library_path(original)
        calls: list[Path] = []

        def recording_write_fn(temp_path: Path) -> None:
            calls.append(Path(temp_path))

        actual_mtime_ms = int(original.stat().st_mtime * 1000)
        stale_mtime_ms = actual_mtime_ms - 1
        # Good props prove the guard is what aborts: were the guard removed, the write would succeed.
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            library_path, tmp_path, recording_write_fn, stale_mtime_ms, library_path.absolute.stat().st_size
        )

        assert result.success is False
        assert result.outcome == "modified_externally"
        assert result.error == "modified_externally"
        assert result.new_mtime_ms is None
        # This abort is not a filesystem-fact classification (DD section 8.6).
        assert result.fs_fact is None
        assert original.exists()
        assert original.read_bytes() == _OLD_BYTES
        assert calls == []
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []
        assert _leftover_names(tmp_path, ".nomarr-bak") == []

    @pytest.mark.spec("20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan")
    @pytest.mark.proves(
        "Changed means the same as for a scan: another modified time or another size, "
        "also on the second try after the audio was recognised as the same."
    )
    @pytest.mark.parametrize("force", [_force_fallback, _force_hardlink])
    def test_another_size_with_the_same_modified_time_aborts_write(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, force
    ) -> None:
        """An editor that keeps the modified time but changes the size is not overwritten."""
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        known = original.stat()
        edited = b"edited by an editor that keeps the time"
        original.write_bytes(edited)
        os.utime(original, ns=(known.st_atime_ns, known.st_mtime_ns))
        assert int(original.stat().st_mtime * 1000) == int(known.st_mtime * 1000)
        calls: list[Path] = []
        force(monkeypatch)
        _stub_probe(monkeypatch)

        result = safe_write_tags(
            _make_library_path(original),
            tmp_path,
            lambda temp_path: calls.append(Path(temp_path)),
            int(known.st_mtime * 1000),
            known.st_size,
        )

        assert result.success is False
        assert result.outcome == "modified_externally"
        assert original.read_bytes() == edited
        assert calls == []
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []
        assert _leftover_names(tmp_path, ".nomarr-bak") == []


class TestSafeWriteInvalidPath:
    """The public ``safe_write_tags`` invalid-path guard returns before touching disk."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("or the operation is refused and nothing is touched")
    def test_invalid_library_path_returns_failure_without_write(
        self,
        tmp_path: Path,
    ) -> None:
        """A known library with an invalid path aborts with the invalid_path fact, never writing."""
        target = tmp_path / "song.mp3"
        library_path = LibraryPath(
            relative="song.mp3",
            absolute=target,
            library_id=1,
            status="not_found",
            reason="missing on disk",
        )
        calls: list[Path] = []

        def recording_write_fn(temp_path: Path) -> None:
            calls.append(Path(temp_path))

        result = safe_write_tags(library_path, tmp_path, recording_write_fn, 0, 0)

        assert result.success is False
        assert result.outcome is None
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "invalid_path"
        assert calls == []
        assert not target.exists()

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("or the operation is refused and nothing is touched")
    def test_invalid_library_path_without_library_reports_library_unresolved(
        self,
        tmp_path: Path,
    ) -> None:
        """An invalid path with no owning library is a domain/config miss, not a filesystem fact."""
        target = tmp_path / "song.mp3"
        library_path = LibraryPath(
            relative="song.mp3",
            absolute=target,
            library_id=None,
            status="not_found",
            reason="missing on disk",
        )
        calls: list[Path] = []

        def recording_write_fn(temp_path: Path) -> None:
            calls.append(Path(temp_path))

        result = safe_write_tags(library_path, tmp_path, recording_write_fn, 0, 0)

        assert result.success is False
        assert result.outcome == "library_unresolved"
        assert result.fs_fact is None
        assert calls == []
        assert not target.exists()


class TestSafeWriteChangeDuringWrite:
    """An edit made by another program while Nomarr copies and writes is never overwritten."""

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("a file that changed since it was read is left as it is")
    @pytest.mark.parametrize("force", [_force_fallback, _force_hardlink])
    def test_edit_during_the_write_keeps_the_other_programs_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, force
    ) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(_OLD_BYTES)
        mtime_ms = int(original.stat().st_mtime * 1000)
        force(monkeypatch)
        _stub_probe(monkeypatch)

        def write_while_another_app_edits(temp_path: Path) -> None:
            Path(temp_path).write_bytes(_NEW_BYTES)
            original.write_bytes(b"edited by another app!")

        result = safe_write_tags(
            _make_library_path(original), tmp_path, write_while_another_app_edits, mtime_ms, original.stat().st_size
        )

        assert result.success is False
        assert result.outcome == "modified_externally"
        assert original.read_bytes() == b"edited by another app!"
        assert _leftover_names(tmp_path, ".nomarr-tmp") == []
