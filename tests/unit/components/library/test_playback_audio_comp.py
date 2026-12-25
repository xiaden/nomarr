"""Songs a browser cannot play are served as a converted copy; the library is never changed.

Chrome and Firefox cannot decode Apple Lossless (ALAC), which about one .m4a in seven of a measured
library holds. An ALAC file is converted once to AAC and cached; other files are served as they are;
the cache keeps the most recently played files up to its size.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from nomarr.components.library import playback_audio_comp as pac
from nomarr.components.library.playback_audio_comp import audio_codec, playable_file
from nomarr.helpers.time_helper import now_s

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg and ffprobe")


def _song(folder: Path, name: str, codec: str, seconds: float = 1.0) -> Path:
    path = folder / name
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-c:a", codec, str(path)],
        check=True,
    )  # fmt: skip
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves(
    "The copy is made on the first play, kept per version of the source file in a cache of bounded size"
)
@pytest.mark.unit
def test_an_alac_file_is_served_as_a_cached_aac_copy_and_the_original_is_untouched(tmp_path: Path) -> None:
    library, cache = tmp_path / "lib", tmp_path / "cache"
    library.mkdir()
    song = _song(library, "lossless.m4a", "alac")
    before = _sha(song)

    served, converted = playable_file(song, cache)

    assert converted and served.parent == cache
    assert audio_codec(served) == "aac"
    assert _sha(song) == before
    again, _ = playable_file(song, cache)
    assert again == served and len(list(cache.glob("*.m4a"))) == 1  # converted once


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("Other codecs are served as they are")
@pytest.mark.unit
@pytest.mark.parametrize(("name", "codec"), [("lossy.m4a", "aac"), ("song.flac", "flac"), ("song.mp3", "libmp3lame")])
def test_files_browsers_can_play_are_served_as_they_are(tmp_path: Path, name: str, codec: str) -> None:
    song = _song(tmp_path, name, codec)
    assert playable_file(song, tmp_path / "cache") == (song, False)
    assert not (tmp_path / "cache").exists()


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("kept per version of the source file in a cache of bounded size")
@pytest.mark.unit
def test_the_cache_keeps_the_most_recently_played_files_within_its_size(tmp_path: Path) -> None:
    library, cache = tmp_path / "lib", tmp_path / "cache"
    library.mkdir()
    songs = [_song(library, f"{i}.m4a", "alac", seconds=2.0) for i in range(3)]
    first, _ = playable_file(songs[0], cache)
    size = first.stat().st_size
    limit = int(size * 2.5)  # room for two copies

    second, _ = playable_file(songs[1], cache, limit)
    playable_file(songs[0], cache, limit)  # played again: now the most recent
    third, _ = playable_file(songs[2], cache, limit)

    left = set(cache.glob("*.m4a"))
    assert third in left and first in left and second not in left


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("a failed conversion is reported")
@pytest.mark.unit
@pytest.mark.parametrize("partial", [False, True], ids=["no-file", "partial-file"])
def test_a_failed_conversion_is_an_error_and_leaves_no_partial_file(tmp_path: Path, monkeypatch, partial: bool) -> None:
    song = _song(tmp_path, "lossless.m4a", "alac")
    real_run = subprocess.run

    def failing(command, **kwargs):
        if command[0] == "ffmpeg":
            if partial:  # it wrote the start of the copy before it failed
                Path(command[-1]).write_bytes(b"half a song")
            return subprocess.CompletedProcess(command, 1, "", "boom")
        return real_run(command, **kwargs)

    monkeypatch.setattr(pac.subprocess, "run", failing)
    with pytest.raises(OSError, match="Could not convert"):
        playable_file(song, tmp_path / "cache")
    assert list((tmp_path / "cache").iterdir()) == []


def _file(path: Path, size: int, age_s: float = 0.0) -> Path:
    path.write_bytes(b"x" * size)
    stamp = now_s().value - age_s
    os.utime(path, (stamp, stamp))
    return path


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("Making room in the cache never removes a copy that is still being made")
@pytest.mark.unit
def test_pruning_keeps_another_requests_unfinished_copy_and_still_bounds_the_cache(tmp_path: Path) -> None:
    old = _file(tmp_path / "a.m4a", 100, age_s=30)
    keep = _file(tmp_path / "b.m4a", 100, age_s=10)
    working = _file(tmp_path / f".{'0' * 32}.m4a", 1000, age_s=5)

    pac._prune(tmp_path, keep, limit=150)

    assert not old.exists() and keep.exists()
    assert working.exists()  # in use, and its size does not push finished copies out
    assert list(tmp_path.glob("[!.]*.m4a")) == [keep]


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("Making room in the cache never removes a copy that is still being made")
@pytest.mark.unit
def test_pruning_removes_an_unfinished_copy_left_by_a_crash(tmp_path: Path) -> None:
    keep = _file(tmp_path / "b.m4a", 100)
    abandoned = _file(tmp_path / f".{'1' * 32}.m4a", 100, age_s=pac._TIMEOUT_S * 3)

    pac._prune(tmp_path, keep, limit=10**6)

    assert keep.exists() and not abandoned.exists()


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.proves("kept per version of the source file in a cache of bounded size")
@pytest.mark.unit
def test_pruning_survives_a_file_removed_by_another_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gone = _file(tmp_path / "a.m4a", 100, age_s=30)
    keep = _file(tmp_path / "b.m4a", 100)
    real_stat = type(gone).stat

    def stat_after_removal(self: Path, **kwargs: Any) -> os.stat_result:
        if self == gone:
            raise FileNotFoundError(self)
        return real_stat(self, **kwargs)

    monkeypatch.setattr(type(gone), "stat", stat_after_removal)
    pac._prune(tmp_path, keep, limit=0)

    assert keep.exists()
