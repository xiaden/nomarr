"""Probe a file's audio with ffprobe and find a lowpass in its spectrum.

The lowpass finder is how upconverted files show up: a 128 kbps MP3 has nothing
above about 16 kHz however it was re-encoded since, while a real lossless
recording keeps content (or at least noise) up to 20-22 kHz. Lossy encoders cut
with a steep filter; natural recordings roll off gradually. So the finder looks
for the steepest drop in the long-term spectrum and only reports it when it is
a wall (tens of dB within a few hundred Hz) with nothing coming back above it.
A file converted to Opus since then has no such wall: Opus fills the range above the old cut with
made-up sound and cuts at 20 kHz itself. So where no wall under 19 kHz is found, a softer step of
12 dB or more between 15.5 and 19 kHz still counts.
"""

from __future__ import annotations

import functools
import json
import logging
import subprocess
import threading
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.conversion.format_policy_comp import SourceAudio
from nomarr.helpers.constants.format_conversion import (
    STEP_ABOVE_BAND_HZ,
    STEP_BELOW_BAND_HZ,
    STEP_MIN_DB,
    STEP_SEARCH_BELOW_HZ,
    STEP_SEARCH_FROM_HZ,
    STEP_SEARCH_STEP_HZ,
)

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

_PROBE_TIMEOUT_S = 60
_DECODE_TIMEOUT_S = 120
_ANALYSIS_SECONDS = 60.0
_FRAME = 4096
_MIN_FRAMES = 7  # four frames' worth of samples: too short to judge below this
_CHUNK_FRAMES = 64  # frames transformed at once (~1 MB of float32)
_READ_SAMPLES = _CHUNK_FRAMES * _FRAME // 2  # samples read from ffmpeg at a time
_SEARCH_FROM_HZ = 8000.0  # lower walls than this are musical, not an encoder's
_WINDOW_HZ = 500.0  # width of the "below" and "above" bands compared at each bin
_SMOOTH_HZ = 100.0
_MIN_WALL_DB = 25.0  # drop across the wall that counts as an encoder lowpass
_SILENT_DB = -110.0  # mean level under which a track is too quiet to judge


class ProbeError(RuntimeError):
    """ffprobe could not read the file."""


def probe_audio(path: Path) -> SourceAudio:
    """Describe the first audio stream of *path*.

    Raises:
        ProbeError: ffprobe failed or found no audio stream.

    """
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        "-select_streams",
        "a:0",
        str(path),
    ]
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=_PROBE_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError(f"ffprobe failed: {exc}") from exc
    if completed.returncode != 0:
        raise ProbeError(completed.stderr.strip()[:300] or "ffprobe failed")
    try:
        data = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ProbeError("ffprobe returned unreadable output") from exc
    streams = data.get("streams") or []
    if not streams:
        raise ProbeError("no audio stream")
    stream = streams[0]
    fmt = data.get("format") or {}
    bit_rate = _int(stream.get("bit_rate")) or _int(fmt.get("bit_rate"))
    bits = _int(stream.get("bits_per_raw_sample")) or _int(stream.get("bits_per_sample"))
    duration = _float(stream.get("duration")) or _float(fmt.get("duration"))
    return SourceAudio(
        codec=str(stream.get("codec_name") or ""),
        bitrate_kbps=round(bit_rate / 1000) if bit_rate else None,
        sample_rate=_int(stream.get("sample_rate")),
        channels=_int(stream.get("channels")),
        bits_per_sample=bits or None,
        duration_seconds=duration,
    )


def _int(value: object) -> int | None:
    try:
        return int(str(value))
    except TypeError, ValueError:
        return None


def _float(value: object) -> float | None:
    try:
        return float(str(value))
    except TypeError, ValueError:
        return None


def measure_cutoff_hz(path: Path, source: SourceAudio) -> int | None:
    """Decode up to a minute from the middle of *path* and return its lowpass, if it has one.

    Returns ``None`` when there is no wall, the track is too quiet or short to
    judge, or decoding fails (the check is advisory; it never blocks a conversion).
    """
    if not source.sample_rate:
        return None
    start = max(0.0, (source.duration_seconds or 0.0) / 2 - _ANALYSIS_SECONDS / 2)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{_ANALYSIS_SECONDS:.0f}",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-ac",
        "1",
        "-f",
        "f32le",
        "-",
    ]
    # Streamed: the decoded minute is never held whole (at 96 kHz it is ~23 MB of
    # float32, and four workers at once made the main process hold ~100 MB each).
    spectrum = _SpectrumSum()
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as exc:
        logger.warning("[conversion] Could not decode %s for the lowpass check: %s", path, exc)
        return None
    killer = threading.Timer(_DECODE_TIMEOUT_S, proc.kill)
    killer.start()
    try:
        assert proc.stdout is not None
        while block := proc.stdout.read(_READ_SAMPLES * 4):
            usable = len(block) - len(block) % 4
            spectrum.add(np.frombuffer(block[:usable], dtype="<f4"))
        returncode = proc.wait()
    finally:
        killer.cancel()
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    if returncode != 0:
        logger.warning("[conversion] Could not decode %s for the lowpass check", path)
        return None
    return _cutoff_from_spectrum(spectrum, source.sample_rate)


def cutoff_from_samples(samples: np.ndarray, sample_rate: int, duration_seconds: float | None = None) -> int | None:
    """The lowpass of a mono signal already in memory, judged on its middle minute; ``None`` as in ``measure_cutoff_hz``.

    The signal is read in blocks, so the minute is never copied whole.
    """
    if sample_rate <= 0 or samples.size == 0:
        return None
    total = duration_seconds if duration_seconds is not None else samples.size / sample_rate
    first = int(max(0.0, total / 2 - _ANALYSIS_SECONDS / 2) * sample_rate)
    last = min(samples.size, first + int(_ANALYSIS_SECONDS * sample_rate))
    spectrum = _SpectrumSum()
    for start in range(first, last, _READ_SAMPLES):
        spectrum.add(np.asarray(samples[start : min(last, start + _READ_SAMPLES)], dtype=np.float32))
    return _cutoff_from_spectrum(spectrum, sample_rate)


def _cutoff_from_spectrum(spectrum: _SpectrumSum, sample_rate: int) -> int | None:
    if spectrum.frames < _MIN_FRAMES or sample_rate <= 0:
        return None
    return cutoff_from_level(spectrum.level_db(), sample_rate)


def step_cutoff(level_db: np.ndarray, sample_rate: int) -> int | None:
    """The centre of the largest soft step in the raw long-term spectrum, if it is big enough to be a lowpass."""
    bin_hz = sample_rate / _FRAME
    freqs = np.arange(level_db.size) * bin_hz
    best_db, best_centre = -np.inf, None
    for centre in range(STEP_SEARCH_FROM_HZ, STEP_SEARCH_BELOW_HZ, STEP_SEARCH_STEP_HZ):
        below = (freqs >= centre - STEP_BELOW_BAND_HZ[0]) & (freqs < centre - STEP_BELOW_BAND_HZ[1])
        above = (freqs >= centre + STEP_ABOVE_BAND_HZ[0]) & (freqs < centre + STEP_ABOVE_BAND_HZ[1])
        if not below.any() or not above.any() or freqs[-1] < centre + STEP_ABOVE_BAND_HZ[1]:
            continue
        step = float(level_db[below].mean() - level_db[above].mean())
        if step > best_db:
            best_db, best_centre = step, centre
    return best_centre if best_db >= STEP_MIN_DB else None


def cutoff_from_level(level_db: np.ndarray, sample_rate: int) -> int | None:
    """The lowpass in a long-term spectrum (dB per bin of a 4096-point transform): a low wall, else a soft step.

    A wall above the steps' range is the last encoder's own and says nothing of an earlier, lower cut,
    so it is the answer only when there is no step.
    """
    wall, judged = _wall_cutoff(level_db, sample_rate)
    if not judged or (wall is not None and wall < STEP_SEARCH_BELOW_HZ):
        return wall
    step = step_cutoff(level_db, sample_rate)
    return wall if step is None else step


def _wall_cutoff(level_db: np.ndarray, sample_rate: int) -> tuple[int | None, bool]:
    """The brick wall in a long-term spectrum, if any, and whether the spectrum could be judged at all."""
    bin_hz = sample_rate / _FRAME
    freqs = np.arange(level_db.size) * bin_hz

    smooth = max(1, round(_SMOOTH_HZ / bin_hz))
    # Padded with the end values: zeros would be 0 dB, a rise at the top of every quiet track.
    padded = np.pad(level_db, (smooth // 2, smooth - 1 - smooth // 2), mode="edge")
    level_db = np.convolve(padded, np.ones(smooth) / smooth, mode="valid")

    body = (freqs > 200) & (freqs < 5000)
    if not body.any() or float(level_db[body].mean()) < _SILENT_DB:
        return None, False

    width = max(2, round(_WINDOW_HZ / bin_hz))
    first = max(width, int(np.ceil(_SEARCH_FROM_HZ / bin_hz)))
    # Leave the top band alone: a resampler's own rolloff right at Nyquist is not an encoder.
    last = level_db.size - width - max(1, round(300 / bin_hz))
    if last <= first:
        return None, False

    # Mean level just below and just above every candidate bin, via cumulative sums.
    cumulative = np.concatenate([[0.0], np.cumsum(level_db)])
    candidates = np.arange(first, last)
    below = (cumulative[candidates] - cumulative[candidates - width]) / width
    above = (cumulative[candidates + width] - cumulative[candidates]) / width
    drops = below - above
    best = int(np.argmax(drops))
    if float(drops[best]) < _MIN_WALL_DB:
        return None, True
    wall = int(candidates[best])
    # A wall means nothing comes back above it: the loudest band above stays well
    # under the level just below the wall.
    rest = level_db[wall + width :]
    if rest.size and float(rest.max()) > float(below[best]) - _MIN_WALL_DB / 2:
        return None, True
    return round(wall * bin_hz), True


class _SpectrumSum:
    """Running long-term power spectrum of a sample stream (Hann frames, 50% overlap).

    Samples arrive in blocks; the tail that does not yet fill a frame is carried
    into the next block, so the result is the same as for the whole signal at once.
    """

    def __init__(self) -> None:
        self._window = np.hanning(_FRAME).astype(np.float32)
        self._carry = np.zeros(0, dtype=np.float32)
        self._total = np.zeros(_FRAME // 2 + 1)
        self.frames = 0

    def add(self, samples: np.ndarray) -> None:
        hop = _FRAME // 2
        buffer = np.concatenate([self._carry, samples]) if self._carry.size else samples
        count = (buffer.size - _FRAME) // hop + 1 if buffer.size >= _FRAME else 0
        for first in range(0, count, _CHUNK_FRAMES):
            last = min(count, first + _CHUNK_FRAMES)
            views = np.lib.stride_tricks.sliding_window_view(buffer, _FRAME)[first * hop : (last - 1) * hop + 1 : hop]
            self._total += (np.abs(np.fft.rfft(views * self._window, axis=1)) ** 2).sum(axis=0)
        self.frames += count
        self._carry = buffer[count * hop :].copy()

    def level_db(self) -> np.ndarray:
        power = self._total / max(1, self.frames)
        level: np.ndarray = 10.0 * np.log10(power + 1e-20)
        return level


@functools.cache
def ffmpeg_has_soxr() -> bool:
    """Whether this ffmpeg was built with libsoxr (the better resampler)."""
    try:
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True, timeout=10, check=False
        )
    except OSError, subprocess.TimeoutExpired:
        return False
    return "--enable-libsoxr" in completed.stdout
