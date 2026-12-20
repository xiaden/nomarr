"""The conversion job: converted files replace originals only once the database follows them.

Proves, on real files with a stand-in database: a FLAC becomes an Opus file in the same folder, the
song's record is moved onto it (so tags and analysis stay), and only then is the original deleted;
a low-bitrate MP3 is converted and flagged for re-acquiring with its source recorded; an Opus file is
left alone; when the database move fails the converted file is removed and the original kept; a file
changed on disk since the last scan is skipped; a song another worker holds is left for the next run;
and every claim taken is released.

"""

from __future__ import annotations

import shutil
import subprocess
import threading
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import REACQUIRE_TAG_NAME, SOURCE_TAG_NAME
from nomarr.workflows.library.convert_library_format_wf import convert_library_format_workflow

if TYPE_CHECKING:
    from pathlib import Path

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
        is_valid=True,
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
    db.library.move_library_song.side_effect = lambda command: command.song_identity if move_ok else None
    db.app.add_claim.side_effect = lambda claim: claim.identity.song.normalized_path not in (busy or set())
    db.app.song_state_membership.return_value = set()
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


def _recorded(db: MagicMock) -> dict[str, dict[str, str]]:
    """Conversion tags recorded per song (normalized path after the move)."""
    found: dict[str, dict[str, str]] = {}
    for call in db.library.replace_song_tags.call_args_list:
        song, assignments = call.args
        found[song.normalized_path] = {a.name: str(a.value) for a in assignments if a.namespace == "nom"}
    return found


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
    assert recorded["Band/a.opus"][SOURCE_TAG_NAME] in ("flac 16-bit 44.1kHz", "flac 24-bit 44.1kHz")
    assert REACQUIRE_TAG_NAME not in recorded["Band/a.opus"]
    assert recorded["Band/b.opus"][REACQUIRE_TAG_NAME] == "mp3 under 224k"
    assert recorded["Band/c.opus"][SOURCE_TAG_NAME].startswith("opus")
    assert result.flagged >= 1
    assert db.app.add_claim.call_count == db.app.remove_claim.call_count == 3


def test_when_the_database_move_fails_the_original_stays(library_root: Path) -> None:
    db = _db([_song(library_root, "Band/a.flac")], move_ok=False)

    result = _run(db, library_root)

    assert (result.converted, result.failed) == (0, 1)
    assert result.failures[0].reason == "database update failed; original kept"
    assert (library_root / "Band/a.flac").exists()
    assert not (library_root / "Band/a.opus").exists()
    assert not [p for p in (library_root / "Band").iterdir() if p.name.startswith(".")]


def test_a_file_changed_since_the_last_scan_is_skipped(library_root: Path) -> None:
    song = _song(library_root, "Band/a.flac")
    (library_root / "Band/a.flac").write_bytes((library_root / "Band/a.flac").read_bytes() + b"\x00")
    db = _db([song])

    result = _run(db, library_root)

    assert result.skip_reasons == {"changed on disk since the last scan": 1}
    assert (library_root / "Band/a.flac").exists()
    db.library.move_library_song.assert_not_called()


def test_a_song_another_worker_holds_is_left_for_the_next_run(library_root: Path) -> None:
    db = _db([_song(library_root, "Band/a.flac")], busy={"Band/a.flac"})

    result = _run(db, library_root)

    assert result.busy == 1
    assert (library_root / "Band/a.flac").exists()
    db.app.remove_claim.assert_not_called()


def test_an_already_assessed_song_keeps_its_recorded_source(library_root: Path) -> None:
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

    db = _db([_song(library_root, "Band/c.opus")])
    db.library.list_tags_for_song.return_value = (
        SongTagAssignment(name=SOURCE_TAG_NAME, value="mp3 128k 44.1kHz", namespace="nom"),
    )

    result = _run(db, library_root)

    assert (result.skipped, result.recorded) == (1, 0)
    db.library.replace_song_tags.assert_not_called()
