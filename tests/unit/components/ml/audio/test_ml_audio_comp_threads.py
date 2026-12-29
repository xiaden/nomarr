"""A decode must not stop the other threads in a worker.

Spec: workers send health frames from a thread (``DiscoveryWorker._health_writer_loop``)
and the monitor marks a worker unhealthy after 9 s without one
(``worker_system_svc/_helpers.py``). Essentia's standard bindings used to hold the GIL
for the whole ``compute()``, so a long decode froze that thread (measured 2.6 s for a
17-minute track, before the build_resources/essentia fix). The patched binding
releases the GIL while the algorithm runs.

Runs only where Essentia is installed (the container images).
"""

from __future__ import annotations

import random
import shutil
import subprocess
import threading
import time
import wave

import numpy as np
import pytest

pytest.importorskip("essentia")

from typing import TYPE_CHECKING

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError, load_audio_mono

if TYPE_CHECKING:
    from pathlib import Path

SOURCE_RATE = 44_100  # differs from the 16 kHz target, so the decode also resamples
SOURCE_SECONDS = 1200


def _write_noise_wav(path: Path) -> None:
    one_second = (np.random.default_rng(0).standard_normal(SOURCE_RATE) * 3000).astype(np.int16).tobytes()
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(SOURCE_RATE)
        for _ in range(SOURCE_SECONDS):
            out.writeframes(one_second)


@pytest.mark.spec("20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod")
@pytest.mark.proves("so a long decode would stop the worker's health messages and the worker would be taken for dead")
@pytest.mark.unit
@pytest.mark.requires_essentia
def test_other_threads_keep_running_while_a_song_decodes(tmp_path: Path) -> None:
    audio = tmp_path / "twenty_minutes.wav"
    _write_noise_wav(audio)

    gaps: list[float] = []
    done = threading.Event()

    def ticker() -> None:
        last = time.perf_counter()
        while not done.is_set():
            time.sleep(0.01)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    thread = threading.Thread(target=ticker, daemon=True)
    thread.start()
    time.sleep(0.05)
    started = time.perf_counter()
    result = load_audio_mono(str(audio))
    decode_seconds = time.perf_counter() - started
    done.set()
    thread.join()

    assert result.duration == pytest.approx(SOURCE_SECONDS, abs=1)
    # The check means nothing if the decode was too quick to starve anyone.
    assert decode_seconds >= 0.2, f"decode took only {decode_seconds:.2f}s; use a longer file"
    longest = max(gaps)
    assert longest < decode_seconds / 4, (
        f"another thread was frozen for {longest:.2f}s of a {decode_seconds:.2f}s decode"
    )


def _write_damaged_flac(path: Path) -> None:
    """Four minutes of pink noise as FLAC, with random bytes over 40 spots in the body."""
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anoisesrc=d=240:c=pink:a=0.3:seed=7", "-ar", "44100", str(path)],
        check=True,
    )  # fmt: skip
    data = bytearray(path.read_bytes())
    rng = random.Random(0)
    for _ in range(40):
        start = rng.randrange(len(data) // 10, len(data) - 4096)
        data[start : start + 512] = bytes(rng.randrange(256) for _ in range(512))
    path.write_bytes(bytes(data))


@pytest.mark.spec("20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod")
@pytest.mark.proves("Songs can be decoded on several threads at once without crashing.")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI to build a damaged FLAC")
def test_songs_can_be_decoded_on_several_threads_at_once(tmp_path: Path, capfd: pytest.CaptureFixture[str]) -> None:
    """Spec: the scanner fingerprints a folder's new files in parallel and workers
    decode the next song while the current one runs, so decodes overlap in one
    process. Essentia's scheduler reached a process-wide "last created network"
    from inside every run and its logger had no lock. With overlapping decodes of
    damaged files the old build logged "No network created" hundreds of times or
    segfaulted (3 of 4 runs of this load; 0 of 4 after the build_resources/essentia
    fix). A crash fails this test by killing the run.

    An empty FLAC is among them: it opens and then fails to set up, and the old
    AudioLoader unreffed a never-initialised packet on the way out (segfault)."""
    from concurrent.futures import ThreadPoolExecutor

    audio = tmp_path / "damaged.flac"
    _write_damaged_flac(audio)

    empty = tmp_path / "empty.flac"
    empty.touch()

    def decode(i: int) -> int:
        if i % 4:
            return len(load_audio_mono(str(audio)).waveform)
        with pytest.raises(AudioLoadCrashError):
            load_audio_mono(str(empty))
        return 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        lengths = set(pool.map(decode, range(128))) - {0}

    assert len(lengths) == 1  # every thread decoded the same audio
    assert "network created" not in capfd.readouterr().err
