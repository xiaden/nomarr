"""Probe a file's audio with ffprobe and find a brick-wall lowpass in its spectrum.

The lowpass finder is how upconverted files show up: a 128 kbps MP3 has nothing
above about 16 kHz however it was re-encoded since, while a real lossless
recording keeps content (or at least noise) up to 20-22 kHz. Lossy encoders cut
with a steep filter; natural recordings roll off gradually. So the finder looks
for the steepest drop in the long-term spectrum and only reports it when it is
a wall (tens of dB within a few hundred Hz) with nothing coming back above it.
"""

from __future__ import annotations

import functools
import json
import logging
import subprocess
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.conversion.format_policy_comp import SourceAudio

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

_PROBE_TIMEOUT_S = 60
_DECODE_TIMEOUT_S = 120
_ANALYSIS_SECONDS = 60.0
_FRAME = 4096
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
    except (TypeError, ValueError):
        return None


def _float(value: object) -> float | None:
    try:
        return float(str(value))
    except (TypeError, ValueError):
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
    try:
        completed = subprocess.run(cmd, capture_output=True, timeout=_DECODE_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("[conversion] Could not decode %s for the lowpass check: %s", path, exc)
        return None
    if completed.returncode != 0:
        logger.warning("[conversion] Could not decode %s for the lowpass check", path)
        return None
    samples = np.frombuffer(completed.stdout, dtype="<f4")
    return lowpass_cutoff_hz(samples, source.sample_rate)


def lowpass_cutoff_hz(samples: np.ndarray, sample_rate: int) -> int | None:
    """Frequency of a brick-wall lowpass in mono *samples*, or ``None`` when there is none."""
    if samples.size < _FRAME * 4 or sample_rate <= 0:
        return None
    level_db = _mean_spectrum_db(samples.astype(np.float64, copy=False))
    bin_hz = sample_rate / _FRAME
    freqs = np.arange(level_db.size) * bin_hz

    smooth = max(1, round(_SMOOTH_HZ / bin_hz))
    level_db = np.convolve(level_db, np.ones(smooth) / smooth, mode="same")

    body = (freqs > 200) & (freqs < 5000)
    if not body.any() or float(level_db[body].mean()) < _SILENT_DB:
        return None

    width = max(2, round(_WINDOW_HZ / bin_hz))
    first = max(width, int(np.ceil(_SEARCH_FROM_HZ / bin_hz)))
    # Leave the top band alone: a resampler's own rolloff right at Nyquist is not an encoder.
    last = level_db.size - width - max(1, round(300 / bin_hz))
    if last <= first:
        return None

    # Mean level just below and just above every candidate bin, via cumulative sums.
    cumulative = np.concatenate([[0.0], np.cumsum(level_db)])
    candidates = np.arange(first, last)
    below = (cumulative[candidates] - cumulative[candidates - width]) / width
    above = (cumulative[candidates + width] - cumulative[candidates]) / width
    drops = below - above
    best = int(np.argmax(drops))
    if float(drops[best]) < _MIN_WALL_DB:
        return None
    wall = int(candidates[best])
    # A wall means nothing comes back above it: the loudest band above stays well
    # under the level just below the wall.
    rest = level_db[wall + width :]
    if rest.size and float(rest.max()) > float(below[best]) - _MIN_WALL_DB / 2:
        return None
    return round(wall * bin_hz)


def _mean_spectrum_db(samples: np.ndarray) -> np.ndarray:
    """Long-term mean power spectrum in dB (Hann frames, 50% overlap), computed in chunks."""
    hop = _FRAME // 2
    window = np.hanning(_FRAME)
    starts = np.arange(0, samples.size - _FRAME + 1, hop)
    total = np.zeros(_FRAME // 2 + 1)
    for chunk_start in range(0, starts.size, 256):
        chunk = starts[chunk_start : chunk_start + 256]
        frames = np.stack([samples[s : s + _FRAME] for s in chunk]) * window
        total += (np.abs(np.fft.rfft(frames, axis=1)) ** 2).sum(axis=0)
    power = total / max(1, starts.size)
    level: np.ndarray = 10.0 * np.log10(power + 1e-20)
    return level


@functools.cache
def ffmpeg_has_soxr() -> bool:
    """Whether this ffmpeg was built with libsoxr (the better resampler)."""
    try:
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "--enable-libsoxr" in completed.stdout
