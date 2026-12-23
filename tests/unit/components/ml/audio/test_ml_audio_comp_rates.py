"""``load_audio_mono_rates`` decodes a file once for several sample rates, with the decoder faked."""

from __future__ import annotations

import sys
import types
from typing import Any

import numpy as np
import pytest

from nomarr.components.ml.audio import ml_audio_comp
from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError, AudioLoadShutdownError, load_audio_mono_rates

_SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"


class _Decoder:
    """A stand-in for ``essentia.standard`` that records what was built and called."""

    def __init__(self, source_rate: int, *, fail: bool = False) -> None:
        self.source_rate = source_rate
        self.fail = fail
        self.fail_resample_to: int | None = None
        self.loaders: list[str] = []
        self.mixers: list[str] = []
        self.resamples: list[tuple[int, int, int]] = []
        self.stereo = np.ones((source_rate, 2), dtype=np.float32)
        self.mono = np.ones(source_rate, dtype=np.float32)

    def module(self) -> types.ModuleType:
        outer = self
        standard = types.ModuleType("essentia.standard")

        class AudioLoader:
            def __init__(self, filename: str) -> None:
                outer.loaders.append(filename)

            def __call__(self) -> tuple[Any, ...]:
                if outer.fail:
                    raise RuntimeError("cannot decode")
                return outer.stereo, outer.source_rate, 2, "md5", 128000, "mp3"

        class MonoMixer:
            def __init__(self, type: str) -> None:
                outer.mixers.append(type)

            def __call__(self, stereo: np.ndarray, channels: int) -> np.ndarray:
                assert stereo is outer.stereo
                assert channels == 2
                return outer.mono

        class Resample:
            def __init__(self, inputSampleRate: int, outputSampleRate: int, quality: int) -> None:  # noqa: N803
                self.rate = outputSampleRate
                outer.resamples.append((inputSampleRate, outputSampleRate, quality))

            def __call__(self, audio: np.ndarray) -> np.ndarray:
                if self.rate == outer.fail_resample_to:
                    raise RuntimeError("resample failed")
                return np.zeros(int(len(audio) * self.rate / outer.source_rate), dtype=np.float32)

        standard.AudioLoader = AudioLoader  # type: ignore[attr-defined]
        standard.MonoMixer = MonoMixer  # type: ignore[attr-defined]
        standard.Resample = Resample  # type: ignore[attr-defined]
        return standard


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch):
    def _install(decoder: _Decoder) -> _Decoder:
        package = types.ModuleType("essentia")
        standard = decoder.module()
        package.standard = standard  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "essentia", package)
        monkeypatch.setitem(sys.modules, "essentia.standard", standard)
        monkeypatch.setattr(ml_audio_comp, "_stop_event", None)
        return decoder

    return _install


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_file_is_decoded_and_mixed_once_and_resampled_once_per_rate(install) -> None:
    decoder = install(_Decoder(44100))

    result = load_audio_mono_rates("/music/a.flac", [16000, 32000])

    assert decoder.loaders == ["/music/a.flac"]
    assert decoder.mixers == ["mix"]
    assert decoder.resamples == [(44100, 16000, 4), (44100, 32000, 4)]
    assert sorted(result) == [16000, 32000]
    assert result[16000].sample_rate == 16000
    assert result[32000].duration == pytest.approx(1.0)
    assert len(result[32000].waveform) == 32000


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_rate_the_file_already_has_is_not_resampled(install) -> None:
    decoder = install(_Decoder(32000))

    result = load_audio_mono_rates("/music/a.flac", [16000, 32000])

    assert decoder.resamples == [(32000, 16000, 4)]
    assert result[32000].waveform is decoder.mono


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_file_that_cannot_be_decoded_is_a_crash(install) -> None:
    install(_Decoder(44100, fail=True))
    with pytest.raises(AudioLoadCrashError):
        load_audio_mono_rates("/music/a.flac", [16000])


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_stop_request_ends_the_load_before_any_decoding(install, monkeypatch: pytest.MonkeyPatch) -> None:
    decoder = install(_Decoder(44100))
    monkeypatch.setattr(ml_audio_comp, "_stop_event", types.SimpleNamespace(is_set=lambda: True))

    with pytest.raises(AudioLoadShutdownError):
        load_audio_mono_rates("/music/a.flac", [16000])

    assert decoder.loaders == []


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_failed_extra_rate_is_left_out_and_does_not_fail_the_load(install) -> None:
    decoder = install(_Decoder(44100))
    decoder.fail_resample_to = 32000

    result = load_audio_mono_rates("/music/a.flac", [16000, 32000])

    assert sorted(result) == [16000]


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_failed_first_rate_is_a_crash(install) -> None:
    decoder = install(_Decoder(44100))
    decoder.fail_resample_to = 16000

    with pytest.raises(AudioLoadCrashError):
        load_audio_mono_rates("/music/a.flac", [16000, 32000])
