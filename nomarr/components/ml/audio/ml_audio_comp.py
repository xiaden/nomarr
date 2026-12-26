"""Audio validation and loading for ML processing."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.audio_probe_comp import cutoff_from_samples
from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult

if TYPE_CHECKING:
    from collections.abc import Sequence

    import numpy as np

    from nomarr.helpers.dto.path_dto import LibraryPath

# Essentia: minimal build (AudioLoader+MonoLoader+MonoMixer+Resample, no TF).
# AudioLoader has crash-hardening patches. Built from build_resources/essentia/.
# Imported lazily (inside functions) so the module loads without essentia installed.
logger = logging.getLogger(__name__)


class AudioLoadCrashError(Exception):
    """Audio file could not be decoded — file should be marked invalid."""


class AudioLoadShutdownError(Exception):
    """Audio load aborted due to worker shutdown."""


# Module-level stop event for shutdown-aware audio loading.
# Set by the worker at startup via set_stop_event().
_stop_event: Any = None


def set_stop_event(event: Any) -> None:
    """Register a stop event for shutdown-aware audio loading.

    The event must support `.is_set() -> bool`. Typically a
    multiprocessing.Event shared with the worker's parent process.
    """
    global _stop_event
    _stop_event = event


def _checked_path(path: LibraryPath | str) -> str:
    """The absolute path to decode.

    Raises:
        ValueError: If a LibraryPath is invalid.
        AudioLoadShutdownError: If shutdown was requested before loading.
    """
    if isinstance(path, str):
        path_str = path
    else:
        if not path.is_valid():
            msg = f"Cannot load audio from invalid path ({path.status}): {path.absolute} - {path.reason}"
            raise ValueError(msg)
        path_str = str(path.absolute)

    if _stop_event is not None and _stop_event.is_set():
        raise AudioLoadShutdownError("Shutdown requested before audio load")
    return path_str


def load_audio_mono(path: LibraryPath | str, target_sr: int = 16000) -> LoadAudioMonoResult:
    """Load an audio file as mono float32 in [-1, 1] at target_sr.

    Uses essentia.standard.MonoLoader — backed by ffmpeg, handles MP3, M4A/AAC,
    FLAC, OGG, WAV, and anything else ffmpeg can decode. Resampling is done
    internally by MonoLoader via libsamplerate (resampleQuality=4).

    Args:
        path: LibraryPath (validated) or str (absolute path, validation bypassed).
        target_sr: Target sample rate in Hz.

    Returns:
        LoadAudioMonoResult with waveform, sample_rate, duration.

    Raises:
        ValueError: If LibraryPath is invalid.
        AudioLoadShutdownError: If shutdown was requested before loading.
        AudioLoadCrashError: If the file cannot be decoded.

    """
    path_str = _checked_path(path)

    try:
        import essentia.standard as _estd  # lazy import

        audio: np.ndarray = _estd.MonoLoader(
            filename=path_str,
            sampleRate=target_sr,
            resampleQuality=4,
        )()
        sr = int(target_sr)
        duration = float(len(audio)) / float(sr) if sr > 0 else 0.0
        return LoadAudioMonoResult(waveform=audio, sample_rate=sr, duration=duration)

    except AudioLoadShutdownError, ValueError:
        raise
    except (RuntimeError, OSError) as exc:
        raise AudioLoadCrashError(f"Failed to decode audio: {path_str}") from exc


def load_audio_mono_rates(
    path: LibraryPath | str, target_rates: Sequence[int], *, measure_cutoff: bool = False
) -> dict[int, LoadAudioMonoResult]:
    """Decode a file once and give its mono waveform at each of target_rates.

    Does what MonoLoader does inside (AudioLoader, MonoMixer, Resample at quality 4), but runs the
    decode and the mix once for all rates, so the result for a rate is the same as ``load_audio_mono``
    gives for it. A rate the file already has is not resampled.

    With *measure_cutoff* the file's own lowpass is measured on the mix at the file's own rate, before any
    resampling, and carried on every result (``source_cutoff_hz``): no second decode, and the mix is not kept
    longer than the rates need it. A measurement that fails leaves ``source_cutoff_measured`` false and never
    fails the song.

    The first rate is the one the caller cannot do without. If resampling to a later rate fails, that rate is
    left out of the result and the caller does without it, so a fault on an extra rate never fails the song.

    Raises:
        ValueError: If LibraryPath is invalid.
        AudioLoadShutdownError: If shutdown was requested before loading.
        AudioLoadCrashError: If the file cannot be decoded.

    """
    path_str = _checked_path(path)
    try:
        import essentia.standard as _estd  # lazy import

        stereo, source_rate, channels, *_ = _estd.AudioLoader(filename=path_str)()
        source_rate = int(source_rate)
        mono: np.ndarray = _estd.MonoMixer(type="mix")(stereo, channels)
        del stereo  # the largest buffer (two channels); the rates only need the mix
        measured, cutoff = False, None
        if measure_cutoff:
            try:
                cutoff = cutoff_from_samples(mono, source_rate)
                measured = True
            except Exception:  # advisory: the song is analysed either way
                logger.warning("[audio] Could not measure the lowpass of %s", path_str, exc_info=True)
        results: dict[int, LoadAudioMonoResult] = {}
        for rate in dict.fromkeys(int(r) for r in target_rates):
            try:
                audio: np.ndarray = (
                    mono
                    if rate == source_rate
                    else _estd.Resample(inputSampleRate=source_rate, outputSampleRate=rate, quality=4)(mono)
                )
            except RuntimeError, OSError:
                if not results:
                    raise
                logger.warning("[audio] Could not resample %s to %d Hz; going on without that rate", path_str, rate)
                continue
            duration = float(len(audio)) / float(rate) if rate > 0 else 0.0
            results[rate] = LoadAudioMonoResult(
                waveform=audio,
                sample_rate=rate,
                duration=duration,
                source_cutoff_measured=measured,
                source_cutoff_hz=cutoff,
            )
        return results

    except AudioLoadShutdownError, ValueError:
        raise
    except (RuntimeError, OSError) as exc:
        raise AudioLoadCrashError(f"Failed to decode audio: {path_str}") from exc
