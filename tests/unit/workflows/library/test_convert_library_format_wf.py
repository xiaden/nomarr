"""The conversion job: converted files replace originals only once the database follows them.

Proves, on real files with a stand-in database: a FLAC becomes an Opus file in the same folder, the
song's record is moved onto it (so tags and analysis stay), and only then is the original deleted;
a low-bitrate MP3 is converted and flagged for re-acquiring with its source recorded; an Opus file is
left alone; when the database move fails the converted file is removed and the original kept (and for a file that
keeps its name, ALAC to AAC, the record is moved before the file is replaced, so the original's bytes
survive a failed or raising move, a failed replace puts the record back, and a tag write that breaks
the finished file is caught by the one check); a file
changed on disk since the last scan is skipped; a song another worker holds is left for the next run;
and every claim taken is released. The converter writes the song's ``nom:`` tags into the new file
itself and marks it written, so a converted song needs no second tag write; the source and
re-acquire reason go on the song row, and, for a converted or dismissed song, in the file as its conversion note.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import mutagen
import pytest

from nomarr.components.conversion.audio_probe_comp import probe_audio
from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.helpers.constants.file_failure_text import UNEXPECTED_FAILURE_TEXT
from nomarr.helpers.constants.file_states import STATE_HYDRATED, STATE_NOT_HYDRATED, STATE_NOT_WRITTEN, STATE_WRITTEN
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.workflows.library import convert_library_format_wf as wf
from nomarr.workflows.library.convert_library_format_wf import convert_library_format_workflow

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI"),
]


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture
def library_root(tmp_path: Path) -> Path:
    root = tmp_path / "music"
    (root / "Band").mkdir(parents=True)
    noise = "anoisesrc=color=pink:amplitude=0.3:duration=8:sample_rate=44100"
    _ffmpeg("-f", "lavfi", "-i", noise, "-ac", "2", "-c:a", "flac", str(root / "Band" / "a.flac"))
    _ffmpeg("-i", str(root / "Band" / "a.flac"), "-c:a", "libmp3lame", "-b:a", "128k", str(root / "Band" / "b.mp3"))
    _ffmpeg("-i", str(root / "Band" / "a.flac"), "-c:a", "libopus", "-b:a", "96k", str(root / "Band" / "c.opus"))
    return root


@pytest.fixture(autouse=True)
def _paths_resolve_inside_the_root(library_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The stored paths resolve inside the library root, as the real check finds for an ordinary library."""
    from nomarr.helpers.dto.path_dto import LibraryPath

    def build(stored_path: str, db: Any, library_id: str | None = None) -> LibraryPath:
        path = Path(stored_path)
        inside = path.resolve().is_relative_to(library_root.resolve())
        return LibraryPath(
            relative=path.name,
            absolute=path,
            library_id=library_id,
            status="valid" if inside else "invalid_config",
            reason=None if inside else "outside the library root",
        )

    monkeypatch.setattr(wf, "build_library_path_from_db", build)


def _song(root: Path, rel: str) -> Song:
    path = root / rel
    stat = path.stat()
    return Song(
        path=str(path),
        normalized_path=rel,
        file_size=stat.st_size,
        modified_time=int(stat.st_mtime * 1000),
        duration_seconds=8.0,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _db(songs: list[Song], *, move_ok: bool = True, busy: set[str] | None = None) -> MagicMock:
    db = MagicMock()
    db.library.list_songs.return_value = songs
    db.library.list_tags_for_song.return_value = ()
    db.library.get_conversion.return_value = None
    db.library.list_assessed_sources.return_value = {}
    db.lidarr.folder_request_delivered.return_value = False
    db.app.get_calibration_version.return_value = "cal-1"
    db.library.move_library_song.side_effect = lambda command: command.song_identity if move_ok else None
    db.app.add_claim.side_effect = lambda claim: claim.identity.song.normalized_path not in (busy or set())
    db.app.song_state_membership.return_value = {STATE_HYDRATED}
    return db


def _run(db: MagicMock, root: Path, **policy: Any):
    library = Library(name="Music", root_path=str(root), library_uuid="lib-1")
    return convert_library_format_workflow(
        db,
        library,
        FormatPolicy(**policy),
        folder=None,
        stop_event=threading.Event(),
        progress=lambda **_: None,
        workers=2,
        worker_id="format-convert:lib-1",
    )


def _recorded(db: MagicMock) -> dict[str, tuple[str, str | None]]:
    """Conversion record (source, re-acquire reason) stored per song (normalized path after the move)."""
    return {
        call.args[0].normalized_path: (call.kwargs["source"], call.kwargs["reacquire"])
        for call in db.library.set_conversion.call_args_list
    }


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("Converting or relocating audio keeps each file and its database record consistent")
def test_flac_and_mp3_become_opus_and_the_originals_go_once_the_database_follows(library_root: Path) -> None:
    songs = [_song(library_root, "Band/a.flac"), _song(library_root, "Band/b.mp3"), _song(library_root, "Band/c.opus")]
    db = _db(songs)

    result = _run(db, library_root)

    assert (result.converted, result.skipped, result.failed) == (2, 1, 0)
    assert result.skip_reasons == {"already Opus": 1}
    files = sorted(p.name for p in (library_root / "Band").iterdir())
    assert files == ["a.opus", "b.opus", "c.opus"]
    moves = {c.args[0].song_identity.normalized_path: c.args[0] for c in db.library.move_library_song.call_args_list}
    assert moves["Band/a.flac"].new_path == str(library_root / "Band/a.opus")
    assert moves["Band/a.flac"].scan.normalized_path == "Band/a.opus"
    recorded = _recorded(db)
    assert recorded["Band/a.opus"][0] in ("flac 16-bit 44.1kHz", "flac 24-bit 44.1kHz")
    assert recorded["Band/a.opus"][1] is None
    assert recorded["Band/b.opus"][1] == "mp3 under 224k"
    assert recorded["Band/c.opus"][0].startswith("opus")
    db.library.replace_song_tags.assert_not_called()  # the record is not tags
    assert result.flagged >= 1
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 3


@pytest.mark.spec("20261223-055551-conversions-queue-the-folders-they-changed-and-lidarr-is-told-to-rescan-")
@pytest.mark.proves("A conversion adds its folder to a durable queue, one entry per folder, and goes on.")
@pytest.mark.parametrize("move_ok", [True, False])
def test_only_a_file_put_in_place_queues_its_folder_for_lidarr(library_root: Path, move_ok: bool) -> None:
    db = _db([_song(library_root, "Band/a.flac")], move_ok=move_ok)
    db.app.get_config_option.return_value.value = "true"  # the Lidarr connection is on
    db.lidarr.queue_folders.return_value = 1

    _run(db, library_root)

    queued = [folder for call in db.lidarr.queue_folders.call_args_list for folder in call.args[0]]
    assert queued == ([str(library_root / "Band")] if move_ok else [])


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves(
    "any failed step leaves the original in place and no temporary file behind, and a failed database update is reported"
)
def test_when_the_database_move_fails_the_original_stays(library_root: Path, caplog: pytest.LogCaptureFixture) -> None:
    """A failure is logged with its path and reason, not only kept for the end-of-run result."""
    db = _db([_song(library_root, "Band/a.flac")], move_ok=False)

    with caplog.at_level(logging.WARNING, logger="nomarr.workflows.library.convert_library_format_wf"):
        result = _run(db, library_root)

    assert "Failed Band/a.flac: database update failed; original kept" in caplog.text

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "database update failed; original kept"
    assert (library_root / "Band/a.flac").exists()
    assert not (library_root / "Band/a.opus").exists()
    assert not [p for p in (library_root / "Band").iterdir() if p.name.startswith(".")]


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves(
    "A path collision, a file changed during conversion or any failed step leaves the original in place"
)
def test_two_sources_for_one_target_never_overwrite_the_first_conversion(library_root: Path) -> None:
    """a.flac and a.mp3 both map to a.opus: the first is converted, the second is left as it is.

    The workers check the target in parallel, so both can pass; the second must not replace the first
    one's file, nor delete it in its cleanup when its move hits the unique path.
    """
    _ffmpeg(
        "-i", str(library_root / "Band/a.flac"), "-c:a", "libmp3lame", "-b:a", "128k", str(library_root / "Band/a.mp3")
    )
    songs = [_song(library_root, "Band/a.flac"), _song(library_root, "Band/a.mp3")]
    db = _db(songs)
    taken: set[str] = set()

    def move(command):  # the real table refuses a second row at one normalized path
        if command.scan.normalized_path in taken:
            return None
        taken.add(command.scan.normalized_path)
        return command.song_identity

    db.library.move_library_song.side_effect = move
    result = _run(db, library_root)

    # Spec: every file stays with its record: one song moved onto a.opus, the other kept as it was.
    assert (result.converted, result.failed) == (1, 0)
    assert result.skip_reasons == {"a.opus already exists": 1}
    assert (library_root / "Band/a.opus").exists()
    moved = db.library.move_library_song.call_args_list
    assert len(moved) == 1
    kept = "Band/a.mp3" if moved[0].args[0].song_identity.normalized_path == "Band/a.flac" else "Band/a.flac"
    assert (library_root / kept).exists()
    assert not [p for p in (library_root / "Band").iterdir() if p.name.startswith(".")]


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("the failure is recorded against what failed and the other backbones, heads and songs still run")
def test_a_song_that_cannot_be_prepared_fails_alone(library_root: Path) -> None:
    """A claim or read error in one song's preparation fails that song; the others still convert.

    An exception in preparation must not escape the job loop and leave the in-flight songs' claims
    and temp files behind.
    """
    db = _db([_song(library_root, "Band/a.flac"), _song(library_root, "Band/b.mp3")])
    real = db.app.add_claim.side_effect

    def add_claim(claim):
        if claim.identity.song.normalized_path == "Band/a.flac":
            raise RuntimeError("claim table unavailable")
        return real(claim)

    db.app.add_claim.side_effect = add_claim
    result = _run(db, library_root)

    assert (result.converted, result.failed) == (1, 1)
    assert result.failures[0].reason == UNEXPECTED_FAILURE_TEXT
    assert (library_root / "Band/a.flac").exists()
    assert (library_root / "Band/b.opus").exists()
    assert not [p for p in (library_root / "Band").iterdir() if p.name.startswith(".")]


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("a file changed during conversion or any failed step leaves the original in place")
def test_a_file_changed_since_the_last_scan_is_skipped(library_root: Path) -> None:
    song = _song(library_root, "Band/a.flac")
    (library_root / "Band/a.flac").write_bytes((library_root / "Band/a.flac").read_bytes() + b"\x00")
    db = _db([song])

    result = _run(db, library_root)

    assert result.skip_reasons == {"changed on disk since the last scan": 1}
    assert (library_root / "Band/a.flac").exists()
    db.library.move_library_song.assert_not_called()


@pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
@pytest.mark.proves("and left for a later run when busy")
def test_a_song_another_worker_holds_is_left_for_the_next_run(library_root: Path) -> None:
    db = _db([_song(library_root, "Band/a.flac")], busy={"Band/a.flac"})

    result = _run(db, library_root)

    assert result.busy == 1
    assert (library_root / "Band/a.flac").exists()
    db.app.remove_claim.assert_not_called()


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.proves("The first source's description is stored once and stays through later conversions")
def test_an_already_assessed_song_keeps_its_recorded_source(library_root: Path) -> None:
    db = _db([_song(library_root, "Band/c.opus")])
    db.library.get_conversion.return_value = ("mp3 128k 44.1kHz", None)

    result = _run(db, library_root)

    assert (result.skipped, result.recorded) == (1, 0)
    db.library.set_conversion.assert_not_called()


@pytest.mark.spec("20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself")
@pytest.mark.proves("A conversion writes the Nomarr tags into the new file itself")
def test_the_converted_file_carries_the_nom_tags_and_needs_no_second_write(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: the new file holds the song's nom: tags (and never the conversion record), and the song
    # is marked written, not queued for another tag write.
    db = _db([_song(library_root, "Band/a.flac")])
    db.library.list_tags_for_song.return_value = (
        SongTagAssignment(name="nom:share-happy", value="38", namespace="nom"),
        SongTagAssignment(name="title", value="A", namespace="default"),
    )
    written: list[tuple[str, str]] = []
    monkeypatch.setattr(wf, "transition_song_state", lambda _db, _songs, old, new: written.append((old, new)))

    result = _run(db, library_root)

    assert result.converted == 1
    tags = mutagen.File(library_root / "Band/a.opus").tags
    keys = {key.upper() for key, _value in tags}  # Vorbis comments: (key, value) pairs
    assert "NOM_SHARE_HAPPY" in keys
    assert not {k for k in keys if "SOURCE" in k or "REACQUIRE" in k}
    assert (STATE_NOT_WRITTEN, STATE_WRITTEN) in written
    assert (STATE_WRITTEN, STATE_NOT_WRITTEN) not in written


@pytest.mark.spec("20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself")
@pytest.mark.proves(
    "When the song's tags changed while it converted, the file holds old tags and is queued for a write instead."
)
def test_tags_edited_during_conversion_queue_a_write(library_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Spec: when the song's tags change while it converts, the file holds the old ones, so the
    # song is queued for a tag write instead of being marked written.
    db = _db([_song(library_root, "Band/a.flac")])
    before = (SongTagAssignment(name="nom:share-happy", value="38", namespace="nom"),)
    after = (SongTagAssignment(name="nom:share-happy", value="40", namespace="nom"),)
    calls = iter([before])
    db.library.list_tags_for_song.side_effect = lambda _song: next(calls, after)
    written: list[tuple[str, str]] = []
    monkeypatch.setattr(wf, "transition_song_state", lambda _db, _songs, old, new: written.append((old, new)))

    _run(db, library_root)

    assert (STATE_WRITTEN, STATE_NOT_WRITTEN) in written
    assert (STATE_NOT_WRITTEN, STATE_WRITTEN) not in written


@pytest.mark.spec("20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted")
@pytest.mark.proves("A restarted conversion leaves out the songs an earlier run finished")
def test_a_restart_leaves_out_songs_an_earlier_run_converted(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: a restarted run starts where the last one stopped. A song already in the target format with
    # a conversion record is counted as "already Opus" without being claimed or opened, and the progress
    # total counts only the songs still to look at.
    songs = [_song(library_root, "Band/a.flac"), _song(library_root, "Band/c.opus")]
    db = _db(songs)
    db.library.list_assessed_sources.return_value = {"Band/c.opus": "opus 96k 48kHz"}
    probed: list[str] = []
    real_probe = wf.probe_audio
    monkeypatch.setattr(wf, "probe_audio", lambda path: probed.append(path.name) or real_probe(path))
    totals: list[int] = []
    library = Library(name="Music", root_path=str(library_root), library_uuid="lib-1")

    result = convert_library_format_workflow(
        db,
        library,
        FormatPolicy(),
        folder=None,
        stop_event=threading.Event(),
        progress=lambda **kw: totals.append(kw["total"]) if "total" in kw else None,
        workers=2,
        worker_id="format-convert:lib-1",
    )

    assert (result.songs, result.converted, result.skipped) == (2, 1, 1)
    assert result.skip_reasons == {"already Opus": 1}
    assert totals == [1]
    assert "c.opus" not in probed
    claimed = [c.args[0].identity.song.normalized_path for c in db.app.add_claim.call_args_list]
    assert claimed == ["Band/a.flac"]


@pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
@pytest.mark.proves("paths read back from the database, which are checked again against the current root")
def test_a_file_that_no_longer_resolves_inside_the_root_is_not_touched(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stored path through a folder link out of the root is neither read, converted nor deleted."""
    from nomarr.helpers.dto.path_dto import LibraryPath

    monkeypatch.setattr(
        wf,
        "build_library_path_from_db",
        lambda *, stored_path, db, library_id: LibraryPath(  # noqa: ARG005 - the caller's own keywords
            relative=stored_path,
            absolute=Path(stored_path),
            library_id=library_id,
            status="invalid_config",
            reason="outside the library root",
        ),
    )
    db = _db([_song(library_root, "Band/a.flac")])

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert (library_root / "Band/a.flac").exists()
    assert not (library_root / "Band/a.opus").exists()
    db.library.move_library_song.assert_not_called()


_RECORD = "20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c"
_CONVERSION_SPEC = "20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv"
_KEPT = "any failed step leaves the original in place and no temporary file behind, and a failed database update is reported"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _no_temp_files(root: Path) -> bool:
    return not [p for p in root.parent.rglob("*") if p.is_file() and p.name.endswith(wf._TEMP_SUFFIX)]


@pytest.fixture
def alac_root(library_root: Path) -> Path:
    """The library plus ``Band/d.m4a``, an ALAC file: converting it to AAC keeps its name."""
    _ffmpeg("-i", str(library_root / "Band/a.flac"), "-c:a", "alac", str(library_root / "Band/d.m4a"))
    return library_root


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("failure", ["false", "raises"])
def test_a_failed_database_update_keeps_an_original_that_has_the_target_name(
    alac_root: Path, failure: str, caplog: pytest.LogCaptureFixture
) -> None:
    # Spec: ALAC to AAC is the same path. The original is only replaced once the record is moved, so a
    # move that returns False or raises leaves the original's bytes as they were and no temp file.
    original = alac_root / "Band/d.m4a"
    before = _sha(original)
    db = _db([_song(alac_root, "Band/d.m4a")], move_ok=False)
    if failure == "raises":
        db.library.move_library_song.side_effect = RuntimeError("connection lost")

    with caplog.at_level(logging.WARNING, logger="nomarr.workflows.library.convert_library_format_wf"):
        result = _run(db, alac_root, target="aac", target_kbps=128)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "database update failed; original kept"
    assert "Failed Band/d.m4a: database update failed; original kept" in caplog.text
    assert _sha(original) == before
    assert probe_audio(original).codec == "alac"
    assert _no_temp_files(alac_root)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_KEPT)
def test_a_same_name_conversion_moves_the_record_before_it_replaces_the_original(alac_root: Path) -> None:
    # Spec: the file in place is the AAC one and the record holds that file's own size and time; the
    # record was moved while the original still lay in place.
    original = alac_root / "Band/d.m4a"
    before = _sha(original)
    seen_at_move: list[str] = []
    db = _db([_song(alac_root, "Band/d.m4a")])
    db.library.move_library_song.side_effect = lambda command: (
        seen_at_move.append(_sha(original)) or command.song_identity
    )

    result = _run(db, alac_root, target="aac", target_kbps=128)

    assert (result.converted, result.failed) == (1, 0)
    assert seen_at_move == [before]
    assert probe_audio(original).codec == "aac"
    stat = original.stat()
    command = db.library.move_library_song.call_args_list[-1].args[0]
    assert (command.scan.file_size, command.scan.modified_time) == (stat.st_size, int(stat.st_mtime * 1000))
    assert command.new_path == str(original)
    assert _no_temp_files(alac_root)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_KEPT)
def test_a_failed_replace_after_the_database_moved_puts_the_record_back(
    alac_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: when the file cannot be put in place after the record moved, the original is kept and the
    # record gets the original's size, time and duration again.
    original = alac_root / "Band/d.m4a"
    before = _sha(original)
    song = _song(alac_root, "Band/d.m4a")
    db = _db([song])

    def refuse(_src: object, _dst: object) -> None:
        raise OSError("read-only file system")

    monkeypatch.setattr(wf.os, "replace", refuse)

    result = _run(db, alac_root, target="aac", target_kbps=128)

    assert (result.converted, result.failed) == (0, 1)
    assert "original kept" in result.failures[0].reason
    assert _sha(original) == before
    commands = [c.args[0] for c in db.library.move_library_song.call_args_list]
    assert len(commands) == 2
    assert commands[0].scan.file_size != song.file_size
    last = commands[-1]
    assert (last.scan.file_size, last.scan.modified_time, last.scan.duration_seconds) == (
        song.file_size,
        song.modified_time,
        song.duration_seconds,
    )
    assert _no_temp_files(alac_root)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_KEPT)
def test_a_failed_replace_and_a_failed_put_back_tell_the_reader_to_scan(
    alac_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = alac_root / "Band/d.m4a"
    before = _sha(original)
    db = _db([_song(alac_root, "Band/d.m4a")])
    answers = iter([True])  # the first move commits; the put-back does not
    db.library.move_library_song.side_effect = lambda command: command.song_identity if next(answers, False) else None

    def refuse(_src: object, _dst: object) -> None:
        raise OSError("read-only file system")

    monkeypatch.setattr(wf.os, "replace", refuse)

    result = _run(db, alac_root, target="aac", target_kbps=128)

    assert result.failed == 1
    assert "scan the library" in result.failures[0].reason
    assert _sha(original) == before


@pytest.mark.spec(_CONVERSION_SPEC)
@pytest.mark.proves("The check runs on the finished file, after its tags and cover art are in it")
def test_a_tag_write_that_breaks_the_finished_file_fails_the_conversion(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: a last write that leaves a damaged file must be caught by the check, which runs after it.
    original = library_root / "Band/a.flac"
    before = _sha(original)

    class Damaging:
        def __init__(self, **_: Any) -> None:
            pass

        def write_unplaced(self, path: Path, *_args: Any, **_kwargs: Any) -> None:
            data = path.read_bytes()
            path.write_bytes(data[: len(data) // 2])

    monkeypatch.setattr(wf, "TagWriter", Damaging)
    db = _db([_song(library_root, "Band/a.flac")])

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert _sha(original) == before
    assert not (library_root / "Band/a.opus").exists()
    assert _no_temp_files(library_root)
    db.library.move_library_song.assert_not_called()


_SPEC_STOPPED = "20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work"


@pytest.mark.spec(_SPEC_STOPPED)
@pytest.mark.proves("No further item is started")
def test_a_stop_while_a_song_runs_finishes_it_and_never_starts_the_queued_one(
    library_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: the song being worked on when the stop comes is finished; the one only queued behind it
    # never starts, is not counted, and its claim is given back. One worker, so the second song is
    # queued while the first runs; the stop is requested once the second is submitted.
    stop = threading.Event()
    gate = threading.Event()
    probed: list[str] = []
    prepared: list[str] = []
    real_probe, real_prepare = wf.probe_audio, wf._prepare

    def probe(path: Path) -> Any:
        gate.wait(timeout=30)
        probed.append(path.name)
        return real_probe(path)

    def prepare(*args: Any) -> Any:
        item = real_prepare(*args)
        prepared.append(args[2].normalized_path)
        if len(prepared) == 2:
            stop.set()
            gate.set()
        return item

    monkeypatch.setattr(wf, "probe_audio", probe)
    monkeypatch.setattr(wf, "_prepare", prepare)
    songs = [_song(library_root, "Band/a.flac"), _song(library_root, "Band/b.mp3"), _song(library_root, "Band/c.opus")]
    db = _db(songs)
    library = Library(name="Music", root_path=str(library_root), library_uuid="lib-1")

    result = convert_library_format_workflow(
        db,
        library,
        FormatPolicy(),
        folder=None,
        stop_event=stop,
        progress=lambda **_: None,
        workers=1,
        worker_id="format-convert:lib-1",
    )

    assert result.cancelled
    assert probed == ["a.flac"]
    assert (result.converted, result.skipped, result.failed, result.busy) == (1, 0, 0, 0)
    assert (library_root / "Band/b.mp3").exists()
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 2
    assert not [p for p in (library_root / "Band").iterdir() if p.name.startswith(".")]


@pytest.mark.spec(_SPEC_STOPPED)
@pytest.mark.proves("A stop request ends a background job in the terminal state cancelled, not complete.")
def test_a_stop_after_the_last_song_started_still_ends_as_cancelled(library_root: Path) -> None:
    stop = threading.Event()
    library = Library(name="Music", root_path=str(library_root), library_uuid="lib-1")
    db = _db([_song(library_root, "Band/c.opus")])

    result = convert_library_format_workflow(
        db,
        library,
        FormatPolicy(),
        folder=None,
        stop_event=stop,
        progress=lambda **kw: stop.set() if kw.get("done") == 1 else None,
        workers=1,
        worker_id="format-convert:lib-1",
    )

    assert result.skipped == 1
    assert result.cancelled


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves("the visible text never contains file paths")
def test_a_file_failure_shows_a_fixed_sentence_and_logs_the_detail(
    library_root: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = str(library_root / "Band" / "a.flac")

    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise wf.TranscodeError(f"ffmpeg failed: {secret}: Invalid data", "the converter could not encode the file")

    monkeypatch.setattr(wf, "transcode", fail)
    with caplog.at_level(logging.WARNING):
        result = _run(_db([_song(library_root, "Band/a.flac")]), library_root)

    assert [f.reason for f in result.failures] == ["the converter could not encode the file"]
    assert f"ffmpeg failed: {secret}: Invalid data" in caplog.text


@pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
@pytest.mark.proves("the visible text never contains file paths")
def test_an_unreadable_file_shows_a_fixed_sentence(library_root: Path) -> None:
    (library_root / "Band/b.mp3").write_bytes(b"not audio")
    song = _song(library_root, "Band/b.mp3")

    result = _run(_db([song]), library_root)

    assert [f.reason for f in result.failures] == ["the file could not be read; it may be damaged"]


@pytest.mark.spec("20261221-012441-a-restarted-format-conversion-leaves-out-songs-an-earlier-run-converted")
@pytest.mark.proves("When the target is AAC, a song recorded as ALAC is looked at again as well")
def test_an_alac_song_is_looked_at_again_when_the_target_is_aac(library_root: Path) -> None:
    from nomarr.components.conversion.format_plan_comp import split_done

    quiet_alac = _song(library_root, "Band/c.opus")
    quiet_alac = replace(quiet_alac, normalized_path="Band/q.m4a", file_size=10_000, duration_seconds=100.0)
    done_aac = replace(quiet_alac, normalized_path="Band/z.m4a")
    db = _db([])
    db.library.list_assessed_sources.return_value = {
        "Band/q.m4a": "alac 16-bit 44.1kHz",
        "Band/z.m4a": "mp3 128k 44.1kHz",
    }
    library = Library(name="Music", root_path=str(library_root), library_uuid="lib-1")

    todo, done = split_done(db, library, [quiet_alac, done_aac], FormatPolicy(target="aac"))

    assert [s.normalized_path for s in todo] == ["Band/q.m4a"]
    assert done == 1


_TAKES_THE_PLACE = "A file that takes the place of the original while the database is updated is kept as well"
_ORIGINAL_STAYS = "20261227-055036-the-original-is-deleted-only-while-the-converted-file-is-still-in-place"
_FOREIGN_STAYS = "20261227-055036-a-failed-conversion-never-deletes-another-program-s-file"
_REPLACEMENT_BYTES = b"another program's file"


def _swap_in(path: Path, *, look_alike: bool) -> int:
    """Put another file at *path* the way an editor does (write beside it, rename over it). Returns its inode.

    ``look_alike``: same bytes, size and modified time as the file it replaces, only a new inode.
    """
    swap = path.with_name("swap.tmp")
    if look_alike:
        shutil.copy2(path, swap)
    else:
        swap.write_bytes(_REPLACEMENT_BYTES)
    os.replace(swap, path)
    return path.stat().st_ino


def _replace_during_the_first_move(
    db: MagicMock, path: Path, *, look_alike: bool, put_back_ok: bool = True
) -> tuple[list[Any], list[int]]:
    """Make the database's first move replace *path* (another program, mid-update).

    Returns the moves seen and, once the move ran, the replacement's inode.
    """
    moves: list[Any] = []
    inodes: list[int] = []

    def move(command: Any) -> Any:
        moves.append(command)
        if len(moves) == 1:
            inodes.append(_swap_in(path, look_alike=look_alike))
        return command.song_identity if len(moves) == 1 or put_back_ok else None

    db.library.move_library_song.side_effect = move
    return moves, inodes


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_TAKES_THE_PLACE)
@pytest.mark.parametrize("look_alike", [False, True], ids=["different-file", "same-size-and-time"])
def test_a_file_put_over_a_same_name_original_during_the_database_update_is_kept(
    alac_root: Path, look_alike: bool
) -> None:
    # Spec: ALAC to AAC keeps the name. The file that took the original's place while the record moved
    # is not replaced; the record goes back to the original's state and the song fails, once.
    path = alac_root / "Band/d.m4a"
    before = _sha(path)
    song = _song(alac_root, "Band/d.m4a")
    db = _db([song])
    moves, inodes = _replace_during_the_first_move(db, path, look_alike=look_alike)

    result = _run(db, alac_root, target="aac", target_kbps=128)

    assert (result.converted, result.skipped, result.failed) == (0, 0, 1)
    assert result.failures[0].reason == "changed on disk during conversion; the file on disk was kept"
    assert path.stat().st_ino == inodes[0]
    assert (path.read_bytes() == _REPLACEMENT_BYTES) is (not look_alike)
    if look_alike:
        assert _sha(path) == before
    assert len(moves) == 2
    assert (moves[1].new_path, moves[1].scan.file_size, moves[1].scan.modified_time) == (
        song.path,
        song.file_size,
        song.modified_time,
    )
    assert moves[1].scan.duration_seconds == song.duration_seconds
    assert (result.bytes_before, result.bytes_after) == (0, 0)
    db.library.set_conversion.assert_not_called()
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 1
    assert _no_temp_files(alac_root)
    assert not (alac_root / "Band/swap.tmp").exists()


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_TAKES_THE_PLACE)
@pytest.mark.parametrize("look_alike", [False, True], ids=["different-file", "same-size-and-time"])
def test_a_file_put_over_the_original_during_the_database_update_is_not_deleted(
    library_root: Path, look_alike: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: FLAC to Opus moves the record onto the new file, then deletes the original. A file that took
    # the original's place meanwhile stays, the record points at it again and the converted file goes.
    path = library_root / "Band/a.flac"
    song = _song(library_root, "Band/a.flac")
    db = _db([song])
    moves, inodes = _replace_during_the_first_move(db, path, look_alike=look_alike)
    states: list[tuple[str, str]] = []
    monkeypatch.setattr(wf, "transition_song_state", lambda _db, _songs, old, new: states.append((old, new)))

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "changed on disk during conversion; the file on disk was kept"
    assert path.stat().st_ino == inodes[0]
    assert not (library_root / "Band/a.opus").exists()
    assert len(moves) == 2
    assert moves[0].new_path == str(library_root / "Band/a.opus")
    assert moves[1].song_identity.normalized_path == "Band/a.opus"
    assert (moves[1].new_path, moves[1].scan.normalized_path) == (song.path, song.normalized_path)
    assert (moves[1].scan.file_size, moves[1].scan.modified_time) == (song.file_size, song.modified_time)
    assert moves[1].scan.duration_seconds == song.duration_seconds
    assert states == []
    assert (result.bytes_before, result.bytes_after) == (0, 0)
    db.library.set_conversion.assert_not_called()
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 1
    assert _no_temp_files(library_root)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_TAKES_THE_PLACE)
def test_a_file_put_over_the_original_that_is_then_gone_is_not_deleted(library_root: Path) -> None:
    # Spec: a source that vanished during the database update has nothing to delete; the record goes back.
    path = library_root / "Band/a.flac"
    db = _db([_song(library_root, "Band/a.flac")])
    moves: list[Any] = []

    def move(command: Any) -> Any:
        moves.append(command)
        if len(moves) == 1:
            path.unlink()
        return command.song_identity

    db.library.move_library_song.side_effect = move

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert not (library_root / "Band/a.opus").exists()
    assert len(moves) == 2
    assert moves[1].new_path == str(path)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(_TAKES_THE_PLACE)
@pytest.mark.parametrize("rel", ["Band/d.m4a", "Band/a.flac"], ids=["same-name", "other-name"])
def test_when_the_record_cannot_be_put_back_the_replacement_is_still_kept_and_the_reader_is_told(
    alac_root: Path, rel: str
) -> None:
    # Spec: the replacement is never destroyed. With the record stuck on the converted file, that file is
    # kept too (a different name) and the failure tells the reader to scan.
    path = alac_root / rel
    db = _db([_song(alac_root, rel)])
    _moves, inodes = _replace_during_the_first_move(db, path, look_alike=False, put_back_ok=False)
    policy = {"target": "aac", "target_kbps": 128} if rel.endswith(".m4a") else {}

    result = _run(db, alac_root, **policy)

    assert (result.converted, result.failed) == (0, 1)
    assert "the file on disk was kept" in result.failures[0].reason
    assert "scan the library" in result.failures[0].reason
    assert path.stat().st_ino == inodes[0]
    assert path.read_bytes() == _REPLACEMENT_BYTES
    assert (alac_root / "Band/a.opus").exists() is (rel == "Band/a.flac")
    assert _no_temp_files(alac_root)


@pytest.mark.spec(_RECORD)
@pytest.mark.proves(
    "A path collision, a file changed during conversion or any failed step leaves the original in place"
)
@pytest.mark.parametrize("rel", ["Band/d.m4a", "Band/a.flac"], ids=["same-name", "other-name"])
@pytest.mark.parametrize("look_alike", [False, True], ids=["different-file", "same-size-and-time"])
def test_a_file_put_over_the_original_while_it_was_encoded_is_kept(
    alac_root: Path, rel: str, look_alike: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: the file that may be replaced or deleted is the one the encoder read, not whatever lies there
    # once it is done.
    path = alac_root / rel
    db = _db([_song(alac_root, rel)])
    inodes: list[int] = []
    encode = wf.transcode

    def encode_then_swap(*args: Any, **kwargs: Any) -> Any:
        converted = encode(*args, **kwargs)
        inodes.append(_swap_in(path, look_alike=look_alike))
        return converted

    monkeypatch.setattr(wf, "transcode", encode_then_swap)
    policy = {"target": "aac", "target_kbps": 128} if rel.endswith(".m4a") else {}

    result = _run(db, alac_root, **policy)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "changed on disk during conversion; original kept"
    assert path.stat().st_ino == inodes[0]
    assert not (alac_root / "Band/a.opus").exists()
    db.library.move_library_song.assert_not_called()
    assert _no_temp_files(alac_root)


@pytest.mark.spec("20261227-060411-a-song-whose-tags-have-not-been-read-yet-is-not-converted")
@pytest.mark.proves("A song whose tags have not been read from its file yet is not converted")
def test_a_song_whose_tags_were_never_read_is_left_alone_and_the_others_are_converted(library_root: Path) -> None:
    # Spec: the first reading of a.flac failed, so the database holds none of its tags. Writing that into
    # the new file would clear its title and artist.
    unread = library_root / "Band/a.flac"
    before = _sha(unread)
    db = _db([_song(library_root, "Band/a.flac"), _song(library_root, "Band/b.mp3")])
    db.app.song_state_membership.side_effect = lambda song: {
        STATE_NOT_HYDRATED if song.normalized_path == "Band/a.flac" else STATE_HYDRATED
    }

    result = _run(db, library_root)

    assert (result.converted, result.skipped, result.failed) == (1, 1, 0)
    assert result.skip_reasons == {"its tags have not been read yet": 1}
    assert _sha(unread) == before
    assert not (library_root / "Band/a.opus").exists()
    assert list(_recorded(db)) == ["Band/b.opus"]
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 2


@pytest.mark.spec("20261227-060411-the-size-and-time-stored-for-a-file-nomarr-wrote-are-those-of-the-file-i")
@pytest.mark.proves("The size and time stored for a file Nomarr wrote are those of the file it put in place")
def test_a_file_that_replaces_a_same_name_conversion_at_once_is_not_recorded_as_nomarrs(
    alac_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Spec: another program replaces d.m4a right after Nomarr put its AAC file there. The record keeps the
    # AAC file's size, so the next scan sees that the file is another one.
    path = alac_root / "Band/d.m4a"
    db = _db([_song(alac_root, "Band/d.m4a")])
    real_replace = os.replace
    placed: list[int] = []

    def replace_then_swap(src: Any, dst: Any) -> None:
        real_replace(src, dst)
        if Path(dst) == path:
            placed.append(path.stat().st_size)
            path.write_bytes(_REPLACEMENT_BYTES)

    monkeypatch.setattr(wf.os, "replace", replace_then_swap)

    _run(db, alac_root, target="aac", target_kbps=128)

    assert path.read_bytes() == _REPLACEMENT_BYTES
    assert db.library.move_library_song.call_args_list[-1].args[0].scan.file_size == placed[0]


def _files(root: Path) -> list[str]:
    return sorted(p.name for p in (root / "Band").iterdir())


@pytest.mark.spec(_ORIGINAL_STAYS)
@pytest.mark.proves("The original is deleted only while the converted file Nomarr put beside it is still there")
@pytest.mark.parametrize("lost", ["removed", "different-file", "same-size-and-time"])
def test_the_original_stays_when_the_converted_file_is_lost_during_the_database_update(
    library_root: Path, lost: str
) -> None:
    # Spec: another program removes or replaces a.opus while the record moves. The FLAC is then the
    # only copy left, so it stays, the record goes back to it and the song fails.
    original, converted = library_root / "Band/a.flac", library_root / "Band/a.opus"
    before = _sha(original)
    song = _song(library_root, "Band/a.flac")
    db = _db([song])
    moves: list[Any] = []

    def move(command: Any) -> Any:
        moves.append(command)
        if len(moves) == 1:
            if lost == "removed":
                converted.unlink()
            else:
                _swap_in(converted, look_alike=lost == "same-size-and-time")
        return command.song_identity

    db.library.move_library_song.side_effect = move

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "another program changed or removed the converted file; original kept"
    assert _sha(original) == before
    assert converted.exists() is (lost != "removed")
    if lost == "different-file":
        assert converted.read_bytes() == _REPLACEMENT_BYTES
    assert len(moves) == 2
    assert moves[1].song_identity.normalized_path == "Band/a.opus"
    assert (moves[1].new_path, moves[1].scan.file_size, moves[1].scan.modified_time) == (
        song.path,
        song.file_size,
        song.modified_time,
    )
    assert (result.bytes_before, result.bytes_after) == (0, 0)
    db.library.set_conversion.assert_not_called()
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 1
    assert _no_temp_files(library_root)


@pytest.mark.spec(_ORIGINAL_STAYS)
@pytest.mark.proves("The original is deleted only while the converted file Nomarr put beside it is still there")
def test_the_original_stays_when_the_converted_file_is_lost_and_the_record_cannot_go_back(library_root: Path) -> None:
    # Spec: the original stays whatever the database answers; the reader is told to scan.
    original = library_root / "Band/a.flac"
    before = _sha(original)
    db = _db([_song(library_root, "Band/a.flac")])
    _replace_during_the_first_move(db, library_root / "Band/a.opus", look_alike=False, put_back_ok=False)

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert "original kept" in result.failures[0].reason
    assert "scan the library" in result.failures[0].reason
    assert _sha(original) == before
    assert (library_root / "Band/a.opus").read_bytes() == _REPLACEMENT_BYTES


@pytest.mark.spec(_FOREIGN_STAYS)
@pytest.mark.proves("a file another program put in its place is never deleted")
@pytest.mark.parametrize("failure", ["false", "raises"])
def test_a_failed_database_update_does_not_delete_another_programs_file_at_the_new_name(
    library_root: Path, failure: str
) -> None:
    # Spec: the clean-up after a failed update removes Nomarr's own converted file, not one that took its place.
    original, converted = library_root / "Band/a.flac", library_root / "Band/a.opus"
    before = _sha(original)
    db = _db([_song(library_root, "Band/a.flac")])

    def move(_command: Any) -> None:
        _swap_in(converted, look_alike=False)
        if failure == "raises":
            raise RuntimeError("connection lost")

    db.library.move_library_song.side_effect = move

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason.startswith("database update failed; original kept")
    assert _sha(original) == before
    assert converted.read_bytes() == _REPLACEMENT_BYTES
    assert _files(library_root) == ["a.flac", "a.opus", "b.mp3", "c.opus"]


@pytest.mark.spec(_FOREIGN_STAYS)
@pytest.mark.proves("a file another program put in its place is never deleted")
def test_a_file_that_replaces_the_converted_one_while_the_record_goes_back_is_not_deleted(library_root: Path) -> None:
    # Spec: the original was replaced during the first update, so the record goes back; during that second
    # update another program replaces a.opus as well. Both of its files stay.
    original, converted = library_root / "Band/a.flac", library_root / "Band/a.opus"
    db = _db([_song(library_root, "Band/a.flac")])
    moves: list[Any] = []

    def move(command: Any) -> Any:
        moves.append(command)
        _swap_in(original if len(moves) == 1 else converted, look_alike=False)
        return command.song_identity

    db.library.move_library_song.side_effect = move

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert len(moves) == 2
    assert original.read_bytes() == _REPLACEMENT_BYTES
    assert converted.read_bytes() == _REPLACEMENT_BYTES


def _converted_b_opus(root: Path, db: MagicMock | None = None) -> tuple[Path, str]:
    """Convert the 128k MP3 and return the new file with the source text recorded for it."""
    db = db or _db([_song(root, "Band/b.mp3")])
    _run(db, root)
    return root / "Band/b.opus", _recorded(db)["Band/b.opus"][0]


def _scan_of(new_file: Path) -> Any:
    """What a scan of a cleared library takes from *new_file*: the hydration payload of its song."""
    from unittest.mock import patch

    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.services.workers.tag_extraction_worker import _extract_hydrate_input

    cleared = MagicMock()  # a database that has never heard of the song or the settings
    cleared.app.get_config_option.return_value = None
    cleared.library.get_song.return_value = _song(new_file.parent.parent, f"Band/{new_file.name}")
    locator = MagicMock()
    path = LibraryPath(relative=new_file.name, absolute=new_file, library_id=None, status="valid", reason=None)
    with patch("nomarr.components.infrastructure.path_comp.build_library_path_for_song", return_value=path):
        return _extract_hydrate_input(cleared, locator)


@pytest.mark.spec("20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from")
@pytest.mark.proves("The conversion writes the source's description into the new file as nom:conversionnote.")
def test_the_converted_file_carries_a_note_of_what_it_was_made_from(library_root: Path) -> None:
    new_file, source = _converted_b_opus(library_root)

    from nomarr.components.conversion.conversion_note_comp import read_conversion_note

    assert read_conversion_note(mutagen.File(new_file).tags) == source
    assert source.startswith("mp3 128k")


@pytest.mark.spec("20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from")
@pytest.mark.proves("The conversion writes the source's description into the new file as nom:conversionnote.")
def test_a_song_assessed_earlier_keeps_its_first_record_in_the_note_of_the_new_file(library_root: Path) -> None:
    db = _db([_song(library_root, "Band/a.flac")])
    db.library.get_conversion.return_value = ("mp3 128k 44.1kHz", "mp3 under 224k")

    _run(db, library_root)

    assert _scan_of(library_root / "Band/a.opus").conversion_source == "mp3 128k 44.1kHz"


@pytest.mark.spec("20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves")
@pytest.mark.proves(
    "After the library is cleared and scanned and analysed again, the songs that were on it are on it again."
)
def test_a_converted_song_is_on_the_re_acquire_list_again_after_the_library_is_cleared_and_scanned(
    library_root: Path,
) -> None:
    new_file, source = _converted_b_opus(library_root)

    hydrated = _scan_of(new_file)  # the cleared database holds nothing: the file is all there is

    assert hydrated.conversion_source == source
    assert hydrated.reacquire_reason == "mp3 under 224k"


@pytest.mark.spec("20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea")
@pytest.mark.proves("Scanning and analysing the same file again does not put it back on the list.")
def test_a_dismissed_song_is_not_on_the_list_again_after_the_library_is_cleared_and_scanned(
    library_root: Path,
) -> None:
    from nomarr.components.tagging.tag_write_plan_comp import with_conversion_note
    from nomarr.components.tagging.tagging_writer_comp import TagWriter
    from nomarr.helpers.constants.format_conversion import DISMISSED_SUFFIX

    new_file, source = _converted_b_opus(library_root)
    TagWriter().write_unplaced(new_file, with_conversion_note(None, source + DISMISSED_SUFFIX), ext="opus")

    hydrated = _scan_of(new_file)

    assert hydrated.conversion_source == source + DISMISSED_SUFFIX
    assert hydrated.reacquire_reason is None


@pytest.mark.spec("20261226-060352-a-lossless-file-first-measured-in-a-folder-nomarr-sent-to-lidarr-is-lida")
@pytest.mark.proves(
    "Lidarr may give the new file another name, or convert it before Nomarr sees it, so neither the song's old path nor the file's format tells which copy it is."
)
@pytest.mark.parametrize(
    ("rel", "delivered", "marked"),
    [("Band/a.flac", True, True), ("Band/a.flac", False, False), ("Band/b.mp3", True, True)],
)
def test_a_short_source_after_a_delivered_download_is_stored_and_noted_as_no_better_copy(
    library_root: Path, rel: str, delivered: bool, marked: bool
) -> None:
    from nomarr.components.conversion.conversion_note_comp import read_conversion_note
    from nomarr.helpers.constants.format_conversion import NO_BETTER_COPY_SUFFIX

    db = _db([_song(library_root, rel)])
    db.lidarr.folder_request_delivered.return_value = delivered

    _run(db, library_root, reacquire_cutoff_hz=25000)  # a 44.1 kHz file is sampled under the bar

    new_file = (library_root / rel).with_suffix(".opus")
    source, reason = _recorded(db)[f"Band/{new_file.name}"]
    assert source.endswith(NO_BETTER_COPY_SUFFIX) is marked
    assert (reason is None) is marked  # left out while the switch is on
    assert read_conversion_note(mutagen.File(new_file).tags) == source
