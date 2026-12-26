"""Analysis measures the sound of a file in the decode it makes anyway.

A fake decoder stands in for Essentia (the dev environment has none): it counts how often the file is
opened and what is resampled, and hands back a signal whose top end is cut. Proves the lowpass is
measured on the mix at the file's own rate, only when asked, from that one decode, and that a failed
measurement never fails the decode.
"""

from __future__ import annotations

import sys
import types
from typing import Any

import numpy as np
import pytest

from nomarr.components.ml.audio import ml_audio_comp
from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono_rates

_SPEC = "20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record"
_RATE = 44100


class _FakeEssentia:
    def __init__(self, mono: np.ndarray) -> None:
        self.mono = mono
        self.opened = 0
        self.resampled_to: list[int] = []
        self.mixed_rates: list[int] = []
        fake = self

        def audio_loader(*, filename: str) -> Any:
            fake.opened += 1
            return lambda: (np.stack([mono, mono], axis=1), _RATE, 2, 0, 0, "")

        def mono_mixer(*, type: str) -> Any:  # Essentia names the parameter
            return lambda stereo, _channels: stereo.mean(axis=1).astype(np.float32)

        def resample(*, inputSampleRate: int, outputSampleRate: int, quality: int) -> Any:  # noqa: N803
            fake.resampled_to.append(outputSampleRate)
            return lambda x: x[:: max(1, inputSampleRate // outputSampleRate)]

        self.standard = types.SimpleNamespace(AudioLoader=audio_loader, MonoMixer=mono_mixer, Resample=resample)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        package = types.ModuleType("essentia")
        package.standard = self.standard  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "essentia", package)
        monkeypatch.setitem(sys.modules, "essentia.standard", self.standard)  # type: ignore[arg-type]


def _lowpassed_noise(seconds: int = 20, cut_hz: float = 17000.0, drop_db: float = 16.0) -> np.ndarray:
    samples = np.random.default_rng(7).standard_normal(seconds * _RATE).astype(np.float32)
    spectrum = np.fft.rfft(samples)
    ramp = np.clip((np.fft.rfftfreq(samples.size, 1 / _RATE) - (cut_hz - 200)) / 400, 0.0, 1.0)
    return np.fft.irfft(spectrum * 10 ** (-drop_db * ramp / 20), n=samples.size).astype(np.float32)


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("the measurement uses that audio and does not open the file again.")
@pytest.mark.unit
def test_the_lowpass_is_measured_in_the_decode_already_made_and_carried_on_every_rate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    essentia = _FakeEssentia(_lowpassed_noise())
    essentia.install(monkeypatch)

    results = load_audio_mono_rates("/music/a.mp3", [16000, 32000], measure_cutoff=True)

    assert essentia.opened == 1
    assert essentia.resampled_to == [16000, 32000]  # no rate beyond the ones asked for
    for result in results.values():
        assert result.source_cutoff_measured is True
        assert result.source_cutoff_hz is not None
        assert abs(result.source_cutoff_hz - 17000) <= 300


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("Files that are never converted would otherwise never be checked.")
@pytest.mark.unit
def test_nothing_is_measured_unless_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    essentia = _FakeEssentia(_lowpassed_noise())
    essentia.install(monkeypatch)
    monkeypatch.setattr(ml_audio_comp, "cutoff_from_samples", lambda *_a, **_k: pytest.fail("measured unasked"))

    results = load_audio_mono_rates("/music/a.mp3", [16000])

    assert results[16000].source_cutoff_measured is False
    assert results[16000].source_cutoff_hz is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("the measurement uses that audio and does not open the file again.")
@pytest.mark.unit
def test_a_failed_measurement_leaves_the_decode_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    essentia = _FakeEssentia(_lowpassed_noise(seconds=3))
    essentia.install(monkeypatch)

    def broken(*_a: object, **_k: object) -> None:
        raise ValueError("no spectrum")

    monkeypatch.setattr(ml_audio_comp, "cutoff_from_samples", broken)

    results = load_audio_mono_rates("/music/a.mp3", [16000], measure_cutoff=True)

    assert results[16000].sample_rate == 16000
    assert len(results[16000].waveform) > 0
    assert results[16000].source_cutoff_measured is False
    assert essentia.opened == 1
