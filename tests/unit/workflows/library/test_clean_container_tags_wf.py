"""The clean-format-tags job: only files that carry other containers' fields are rewritten.

Proves, on real files with a stand-in database: a file with M4A leftovers is cleaned, its new size and
modified time are stored (so the next scan does not see it as changed) and the removed names are
counted; the rewrite goes through the tag writer's safe write; M4A files are not even opened; a clean
file is neither claimed nor touched; a file changed on disk since the last scan is skipped; a song
another worker holds is left alone; a stop request ends the job early; and every claim taken is
released.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from mutagen.oggopus import OggOpus

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.workflows.library import clean_container_tags_wf
from nomarr.workflows.library.clean_container_tags_wf import clean_container_tags_workflow

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI"),
]


def _opus(path: Path, *, leftovers: bool) -> None:
    noise = "anoisesrc=color=pink:amplitude=0.3:duration=2:sample_rate=48000"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", noise, "-c:a", "libopus", "-b:a", "64k", str(path)],
        check=True,
    )
    opus = OggOpus(str(path))
    tags: Any = opus.tags
    tags["title"] = [path.stem]
    if leftovers:
        tags["major_brand"] = ["mp42"]
        tags["iTunSMPB"] = [" 00000000 00000640"]
        tags["MusicBrainz Album Id"] = ["album-1"]
    opus.save()


@pytest.fixture(autouse=True)
def _paths_from_the_stored_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stand-in database has no library config; resolve stored paths as they are."""

    def build(stored_path: str, db: object, library_id: str | None = None) -> LibraryPath:
        path = Path(stored_path)
        return LibraryPath(relative=path.name, absolute=path, library_id=library_id, status="valid")

    monkeypatch.setattr(clean_container_tags_wf, "build_library_path_from_db", build)


@pytest.fixture
def library_root(tmp_path: Path) -> Path:
    root = tmp_path / "music"
    (root / "Band").mkdir(parents=True)
    _opus(root / "Band" / "dirty.opus", leftovers=True)
    _opus(root / "Band" / "clean.opus", leftovers=False)
    return root


def _song(root: Path, rel: str) -> Song:
    path = root / rel
    stat = path.stat()
    return Song(
        path=str(path),
        normalized_path=rel,
        file_size=stat.st_size,
        modified_time=int(stat.st_mtime * 1000),
        duration_seconds=2.0,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _db(songs: list[Song], *, busy: set[str] | None = None) -> MagicMock:
    db = MagicMock()
    db.library.list_songs.return_value = songs
    db.library.move_library_song.side_effect = lambda command: command.song_identity
    db.app.add_claim.side_effect = lambda claim: claim.identity.song.normalized_path not in (busy or set())
    return db


def _run(db: MagicMock, root: Path, stop: threading.Event | None = None):
    library = Library(name="Music", root_path=str(root), library_uuid="lib-1")
    return clean_container_tags_workflow(
        db, library, folder=None, stop_event=stop or threading.Event(), progress=lambda **_: None, worker_id="w"
    )


def _claimed(db: MagicMock) -> list[str]:
    return [call.args[0].identity.song.normalized_path for call in db.app.add_claim.call_args_list]


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("Known foreign container fields are removed")
def test_only_the_file_with_leftovers_is_rewritten_and_its_new_stat_stored(library_root: Path) -> None:
    dirty, clean = _song(library_root, "Band/dirty.opus"), _song(library_root, "Band/clean.opus")
    clean_before = (library_root / "Band/clean.opus").read_bytes()
    db = _db([clean, dirty])

    result = _run(db, library_root)

    assert (result.files, result.cleaned, result.failed, result.skipped, result.busy) == (2, 1, 0, 0, 0)
    assert result.removed == {"major_brand": 1, "itunsmpb": 1}
    assert result.renamed == 1
    tags: Any = OggOpus(str(library_root / "Band/dirty.opus")).tags
    assert {key.lower() for key, _ in tags} & {"major_brand", "itunsmpb"} == set()
    assert tags["title"] == ["dirty"]
    assert (library_root / "Band/clean.opus").read_bytes() == clean_before
    assert _claimed(db) == ["Band/dirty.opus"]
    (command,) = [call.args[0] for call in db.library.move_library_song.call_args_list]
    stat = (library_root / "Band/dirty.opus").stat()
    assert command.new_path == dirty.path
    assert command.scan.file_size == stat.st_size
    assert command.scan.modified_time == int(stat.st_mtime * 1000)
    assert db.app.release_claim.call_count + db.app.remove_claim.call_count >= 1


@pytest.mark.spec("20261225-230735-a-file-counts-as-changed-for-a-tag-write-the-way-it-does-for-a-scan")
@pytest.mark.proves("The write stops when the original changed since the caller read it.")
def test_a_file_changed_since_the_scan_is_skipped(library_root: Path) -> None:
    dirty = _song(library_root, "Band/dirty.opus")
    stale = replace(dirty, file_size=dirty.file_size + 1)
    before = (library_root / "Band/dirty.opus").read_bytes()

    result = _run(_db([stale]), library_root)

    assert (result.cleaned, result.skipped) == (0, 1)
    assert (library_root / "Band/dirty.opus").read_bytes() == before


@pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
@pytest.mark.proves("and left for a later run when busy")
def test_a_song_another_worker_holds_is_left_alone(library_root: Path) -> None:
    dirty = _song(library_root, "Band/dirty.opus")
    before = (library_root / "Band/dirty.opus").read_bytes()

    result = _run(_db([dirty], busy={"Band/dirty.opus"}), library_root)

    assert (result.cleaned, result.busy) == (0, 1)
    assert (library_root / "Band/dirty.opus").read_bytes() == before


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.proves("No further item is started")
def test_a_stop_request_ends_the_job_before_the_next_file(library_root: Path) -> None:
    stop = threading.Event()
    stop.set()

    result = _run(_db([_song(library_root, "Band/dirty.opus")]), library_root, stop)

    assert result.cleaned == 0
    assert result.cancelled


@pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
@pytest.mark.proves("A tag write goes to a temporary copy that is probed before it replaces the original")
def test_the_rewrite_goes_through_the_safe_write(library_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[int, int]] = []
    real = clean_container_tags_wf.safe_write_tags

    def spy(library_path: LibraryPath, root: Path, write_fn: Any, expected_mtime_ms: int, expected_size: int) -> Any:
        calls.append((expected_mtime_ms, expected_size))
        return real(library_path, root, write_fn, expected_mtime_ms, expected_size)

    monkeypatch.setattr(clean_container_tags_wf, "safe_write_tags", spy)
    dirty = _song(library_root, "Band/dirty.opus")

    result = _run(_db([dirty]), library_root)

    assert result.cleaned == 1
    assert calls == [(dirty.modified_time, dirty.file_size)]
    assert not list((library_root / "Band").glob(".*"))  # no temp file left beside it


@pytest.mark.spec("20261225-230726-container-cleanup-keeps-itunes-gapless-data-and-leaves-mp4-files-alone")
@pytest.mark.proves("MP4 files are left alone.")
def test_m4a_files_are_not_opened(library_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    m4a = library_root / "Band" / "song.m4a"
    m4a.write_bytes(b"not really an m4a")
    opened: list[str] = []
    real = clean_container_tags_wf.clean_file

    def spy(path: Path, *, dry_run: bool = False) -> Any:
        opened.append(Path(path).suffix)
        return real(path, dry_run=dry_run)

    monkeypatch.setattr(clean_container_tags_wf, "clean_file", spy)

    result = _run(_db([_song(library_root, "Band/song.m4a"), _song(library_root, "Band/clean.opus")]), library_root)

    assert result.files == 1
    assert ".m4a" not in opened
    assert result.failed == 0


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.proves("No further item is started")
def test_a_file_queued_when_the_stop_comes_is_never_started(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: one worker, two files submitted; the stop arrives once both are submitted, while the first
    # is being read. The first is finished, the second never starts, and the job ends as cancelled.
    monkeypatch.setattr(clean_container_tags_wf, "CLEAN_CONCURRENCY", 1)
    stop = threading.Event()
    gate = threading.Event()
    submitted: list[int] = []

    class StoppingPool(ThreadPoolExecutor):
        def submit(self, fn: Any, /, *args: Any, **kwargs: Any) -> Any:
            future = super().submit(fn, *args, **kwargs)
            submitted.append(1)
            if len(submitted) == 2:
                stop.set()
                gate.set()
            return future

    monkeypatch.setattr(clean_container_tags_wf, "ThreadPoolExecutor", StoppingPool)
    read: list[str] = []
    real = clean_container_tags_wf.clean_file

    def spy(path: Path, **kwargs: Any) -> Any:
        gate.wait(timeout=30)
        read.append(path.name)
        return real(path, **kwargs)

    monkeypatch.setattr(clean_container_tags_wf, "clean_file", spy)
    db = _db([_song(library_root, "Band/clean.opus"), _song(library_root, "Band/dirty.opus")])

    result = _run(db, library_root, stop)

    assert result.cancelled
    assert read == ["clean.opus"]
    assert (result.cleaned, result.skipped, result.busy, result.failed) == (0, 0, 0, 0)


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves("the visible text never contains file paths")
def test_an_unreadable_file_shows_a_fixed_sentence_and_logs_the_detail(
    library_root: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(path: Path, **_kwargs: Any) -> Any:
        raise OSError(f"cannot open {path}")

    monkeypatch.setattr(clean_container_tags_wf, "clean_file", broken)
    with caplog.at_level("WARNING"):
        result = _run(_db([_song(library_root, "Band/dirty.opus")]), library_root)

    assert [f.reason for f in result.failures] == ["the file could not be read; it may be damaged"]
    assert str(library_root / "Band/dirty.opus") in caplog.text
