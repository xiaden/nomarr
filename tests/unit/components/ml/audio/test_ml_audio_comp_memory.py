"""Decoding a song must not leave memory behind.

AudioLoader reads packets until one belongs to the audio stream; it overwrote every other stream's
packet without freeing it, so an m4a's embedded cover art (often 50-500 KB) leaked on every decode
(measured with valgrind, build_resources/essentia). The scan decodes each new file to fingerprint
it, so the leak grew with the library. The fixed AudioLoader frees a skipped packet before reading
the next.

Runs only where Essentia and ffmpeg are installed (the container images).
"""

from __future__ import annotations

import shutil
import subprocess
from typing import TYPE_CHECKING

import pytest

pytest.importorskip("essentia")

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono

if TYPE_CHECKING:
    from pathlib import Path

DECODES = 200
COVER_SIDE = 900  # a noisy 900x900 JPEG: several hundred KB, like real cover art


def _rss_mb() -> float:
    with open("/proc/self/statm") as statm:
        return int(statm.read().split()[1]) * 4096 / 2**20


def _m4a_with_cover(tmp_path: Path) -> Path:
    cover = tmp_path / "cover.jpg"
    song = tmp_path / "song.m4a"
    run = lambda *args: subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)  # noqa: E731
    run(
        "-f",
        "lavfi",
        "-i",
        f"nullsrc=s={COVER_SIDE}x{COVER_SIDE},geq=random(1)*255:128:128",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(cover),
    )
    run(
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-i", str(cover),
        "-map", "0", "-map", "1", "-c:a", "aac", "-c:v", "copy", "-disposition:v", "attached_pic",
        str(song),
    )  # fmt: skip
    return song


@pytest.mark.spec("20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-")
@pytest.mark.proves("Nomarr's Essentia build frees the packets of streams it skips")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg to build the m4a")
def test_decoding_an_m4a_with_cover_art_leaves_no_memory_behind(tmp_path: Path) -> None:
    song = _m4a_with_cover(tmp_path)
    cover_kb = (tmp_path / "cover.jpg").stat().st_size / 1024
    for _ in range(20):  # let the allocator reach its working size
        load_audio_mono(str(song))
    before = _rss_mb()
    for _ in range(DECODES):
        load_audio_mono(str(song))
    grown_kb = (_rss_mb() - before) * 1024

    # Leaking the cover once per decode would grow by DECODES x cover_kb (tens of MB).
    assert cover_kb > 100, "the fixture needs a large cover to make a leak visible"
    assert grown_kb < 0.1 * DECODES * cover_kb, f"grew {grown_kb:.0f} KB over {DECODES} decodes"
