"""The batched log-mel matches Essentia's per-frame chain.

Spec: ``compute_log_mel`` must produce the spectrogram the backbones were built on:
Essentia Windowing -> Spectrum -> MelBands -> UnaryOperator(identity, scale, shift)
-> UnaryOperator(compression), one frame every ``hop_length`` samples while a whole
``n_fft`` frame fits (parameters from TensorflowInputMusiCNN.cpp and
TensorflowInputVGGish.cpp). The reference below is that chain, as Nomarr ran it
until the batched version replaced it for speed. A mismatch changes every
embedding, so the tolerance is float32 rounding, not "close enough".

Runs only where Essentia is installed (the container images).
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("essentia")

import essentia.standard as es

from nomarr.components.ml.audio.ml_preprocess_comp import (
    BackbonePreprocessParams,
    compute_log_mel,
    get_params,
)

BACKBONES = ["effnet", "musicnn", "vggish", "yamnet"]
PROBE_WAV = Path(__file__).resolve().parents[4] / "fixtures" / "ml_probe_audio.wav"
# Both paths round in float32, in different orders. The bound is set from measurement:
# MusiCNN-style chains differ by ~1e-5; VGGish-style log(x + 0.01) amplifies tiny
# differences in near-silent bands to ~5e-4. Each bound leaves about 2x headroom.
TOLERANCE = {"effnet": 5e-5, "musicnn": 5e-5, "vggish": 1e-3, "yamnet": 1e-3}


def _reference_log_mel(waveform: np.ndarray, params: BackbonePreprocessParams) -> np.ndarray:
    fft_size = params.n_fft + params.zero_padding
    windowing = es.Windowing(
        size=params.n_fft, normalized=False, zeroPadding=params.zero_padding, zeroPhase=params.zero_phase
    )
    spectrum = es.Spectrum(size=fft_size)
    mel_bands = es.MelBands(
        inputSize=fft_size // 2 + 1,
        numberBands=params.n_mels,
        sampleRate=float(params.sample_rate),
        lowFrequencyBound=params.fmin,
        highFrequencyBound=params.fmax,
        warpingFormula=params.warping_formula,
        type=params.mel_type,
        weighting=params.weighting,
        normalize=params.normalize,
    )
    linear = es.UnaryOperator(type="identity", shift=params.post_shift, scale=params.post_scale)
    compress = es.UnaryOperator(type=params.compression)
    audio = waveform.astype(np.float32)
    frames = []
    pos = 0
    while pos + params.n_fft <= len(audio):
        frames.append(compress(linear(mel_bands(spectrum(windowing(audio[pos : pos + params.n_fft]))))))
        pos += params.hop_length
    if not frames:
        return np.empty((0, params.n_mels), dtype=np.float32)
    return np.asarray(frames, dtype=np.float32)


def _probe_audio() -> np.ndarray:
    with wave.open(str(PROBE_WAV), "rb") as source:
        assert source.getframerate() == 16_000 and source.getnchannels() == 1 and source.getsampwidth() == 2
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype=np.int16)
    return samples.astype(np.float32) / 32768.0


def _float64_log_mel(waveform: np.ndarray, params: BackbonePreprocessParams) -> np.ndarray:
    """The same chain in float64 with Essentia's own window and filter weights."""
    fft_size = params.n_fft + params.zero_padding
    window = es.Windowing(
        size=params.n_fft, normalized=False, zeroPadding=params.zero_padding, zeroPhase=params.zero_phase
    )
    window_map = np.stack([window(row) for row in np.eye(params.n_fft, dtype=np.float32)]).astype(np.float64)
    bands = es.MelBands(
        inputSize=fft_size // 2 + 1,
        numberBands=params.n_mels,
        sampleRate=float(params.sample_rate),
        lowFrequencyBound=params.fmin,
        highFrequencyBound=params.fmax,
        warpingFormula=params.warping_formula,
        type=params.mel_type,
        weighting=params.weighting,
        normalize=params.normalize,
    )
    filterbank = np.stack([bands(row) for row in np.eye(fft_size // 2 + 1, dtype=np.float32)]).astype(np.float64)
    audio = waveform.astype(np.float32).astype(np.float64)
    if len(audio) < params.n_fft:
        return np.empty((0, params.n_mels))
    frames = np.lib.stride_tricks.sliding_window_view(audio, params.n_fft)[:: params.hop_length]
    spectrum = np.abs(np.fft.rfft(frames @ window_map, axis=1))
    if params.mel_type == "power":
        spectrum = spectrum**2
    mel = np.maximum(spectrum @ filterbank * params.post_scale + params.post_shift, 1e-30)
    return np.log10(mel) if params.compression == "log10" else np.log(mel)


def _assert_matches(waveform: np.ndarray, backbone: str) -> None:
    params = get_params(backbone)
    expected = _reference_log_mel(waveform, params)
    actual = compute_log_mel(waveform, params)
    assert actual.dtype == np.float32
    assert actual.shape == expected.shape
    if not expected.size:
        return
    assert float(np.max(np.abs(actual - expected))) < TOLERANCE[backbone]
    # And the remaining gap is Essentia's rounding, not ours: the batched path is no
    # farther from the float64 result than Essentia is, give or take a few float32
    # steps of the output (below that, "closer" is noise).
    exact = _float64_log_mel(waveform, params)
    float32_steps = 4 * float(np.finfo(np.float32).eps) * float(np.max(np.abs(exact)))
    ours = float(np.max(np.abs(actual - exact)))
    essentias = float(np.max(np.abs(expected - exact)))
    assert ours <= max(essentias, float32_steps)


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("The audio frontend reproduces Essentia's exactly and is not tuned")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.parametrize("backbone", BACKBONES)
def test_real_music_matches_the_per_frame_chain(backbone: str) -> None:
    _assert_matches(_probe_audio(), backbone)


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("The audio frontend reproduces Essentia's exactly and is not tuned")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.parametrize("backbone", BACKBONES)
def test_loud_noise_and_silence_match_the_per_frame_chain(backbone: str) -> None:
    rng = np.random.default_rng(7)
    noise = rng.uniform(-1.0, 1.0, 16_000 * 3).astype(np.float32)
    silence = np.zeros(16_000, dtype=np.float32)  # every band hits the log clip
    _assert_matches(np.concatenate([noise, silence, noise * 1e-4]), backbone)


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("with 512-sample frames, 256-sample hops")
@pytest.mark.unit
@pytest.mark.requires_essentia
@pytest.mark.parametrize("backbone", BACKBONES)
def test_frame_count_follows_whole_frames_only(backbone: str) -> None:
    params = get_params(backbone)
    rng = np.random.default_rng(3)
    for length in (0, params.n_fft - 1, params.n_fft, params.n_fft + params.hop_length - 1, 50_001):
        _assert_matches(rng.standard_normal(length).astype(np.float32) * 0.1, backbone)


@pytest.mark.spec("20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front")
@pytest.mark.proves("The audio frontend reproduces Essentia's exactly and is not tuned")
@pytest.mark.unit
@pytest.mark.requires_essentia
def test_long_songs_cross_block_boundaries_unchanged() -> None:
    params = get_params("musicnn")
    rng = np.random.default_rng(11)
    # More frames than one block (4096), ending part-way through the next.
    waveform = rng.standard_normal(params.hop_length * 9000).astype(np.float32) * 0.1
    _assert_matches(waveform, "musicnn")
