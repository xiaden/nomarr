"""Songs a browser cannot play are served as a converted copy; the library is never changed.

Chrome and Firefox cannot decode Apple Lossless (ALAC), which about one .m4a in seven of a measured
library holds. An ALAC file is converted once to AAC and cached; other files are served as they are;
the cache keeps the most recently played files up to its size.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library import playback_audio_comp as pac
from nomarr.components.library.playback_audio_comp import audio_codec, playable_file

if TYPE_CHECKING:
    from pathlib import Path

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
@pytest.mark.unit
@pytest.mark.proves("Converted copies are cached by source-file version, reused on subsequent playback requests")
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
@pytest.mark.unit
@pytest.mark.parametrize(("name", "codec"), [("lossy.m4a", "aac"), ("song.flac", "flac"), ("song.mp3", "libmp3lame")])
@pytest.mark.proves(
    "Audio using other codecs, or playback without a configured cache, continues to serve the original file"
)
def test_files_browsers_can_play_are_served_as_they_are(tmp_path: Path, name: str, codec: str) -> None:
    song = _song(tmp_path, name, codec)
    assert playable_file(song, tmp_path / "cache") == (song, False)
    assert not (tmp_path / "cache").exists()


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.unit
@pytest.mark.proves("playback without a configured cache, continues to serve the original file")
def test_without_a_cache_folder_nothing_is_converted(tmp_path: Path) -> None:
    song = _song(tmp_path, "lossless.m4a", "alac")
    assert playable_file(song, None) == (song, False)


@pytest.mark.spec("20261221-061019-browser-playback-transcodes-alac-copies-without-changing-library-audio")
@pytest.mark.unit
@pytest.mark.proves("old cached copies are pruned to a bounded cache size")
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
@pytest.mark.unit
@pytest.mark.proves("conversion failures are reported rather than returning a misleading successful playback response")
def test_a_failed_conversion_is_an_error_and_leaves_no_partial_file(tmp_path: Path, monkeypatch) -> None:
    song = _song(tmp_path, "lossless.m4a", "alac")
    real_run = subprocess.run

    def failing(command, **kwargs):
        if command[0] == "ffmpeg":
            return subprocess.CompletedProcess(command, 1, "", "boom")
        return real_run(command, **kwargs)

    monkeypatch.setattr(pac.subprocess, "run", failing)
    with pytest.raises(OSError, match="Could not convert"):
        playable_file(song, tmp_path / "cache")
    assert list((tmp_path / "cache").iterdir()) == []
