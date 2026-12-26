"""Finding the lost top end of a file in its long-term spectrum.

Synthetic noise is shaped in the frequency domain, so each case knows where its cut is and how deep: a
soft step of 12 dB or more between 15.5 and 19 kHz is a lost top end, a smaller or a farther one is not, and
only the middle minute of a signal is judged.
"""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.conversion.audio_probe_comp import cutoff_from_level, cutoff_from_samples, step_cutoff

_SPEC = "20261226-024250-a-drop-of-12-db-between-15-5-and-19-khz-counts-as-a-lost-top-end"
_RATE = 44100
_BIN_HZ = _RATE / 4096


def _noise(seconds: float, cut_hz: float | None, drop_db: float, slope_hz: float = 400.0, seed: int = 1) -> np.ndarray:
    """White noise with its level dropping by *drop_db* over *slope_hz* around *cut_hz* (full band when None)."""
    rng = np.random.default_rng(seed)
    samples = rng.standard_normal(int(seconds * _RATE)).astype(np.float32)
    if cut_hz is None:
        return samples
    spectrum = np.fft.rfft(samples)
    freqs = np.fft.rfftfreq(samples.size, 1 / _RATE)
    ramp = np.clip((freqs - (cut_hz - slope_hz / 2)) / slope_hz, 0.0, 1.0)
    return np.fft.irfft(spectrum * 10 ** (-drop_db * ramp / 20), n=samples.size).astype(np.float32)


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("12 dB found 427 of 430 made from a source that was cut and 4 of 500 made from a lossless one.")
@pytest.mark.unit
@pytest.mark.parametrize("cut_hz", [16000, 17000, 18500])
def test_a_soft_drop_of_twelve_db_or_more_is_a_lost_top_end_where_it_is(cut_hz: int) -> None:
    found = cutoff_from_samples(_noise(20, cut_hz, drop_db=16), _RATE)

    assert found is not None
    assert abs(found - cut_hz) <= 300


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("The level just below a frequency is compared with the level just above it.")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("cut_hz", "drop_db"),
    [
        (17000, 9.0),  # too shallow
        (14000, 18.0),  # below the range searched
        (20500, 18.0),  # above it
        (None, 0.0),  # nothing cut
    ],
)
def test_a_shallow_drop_or_one_outside_15_5_to_19_khz_is_not_flagged(cut_hz: int | None, drop_db: float) -> None:
    assert cutoff_from_samples(_noise(20, cut_hz, drop_db), _RATE) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("The level just below a frequency is compared with the level just above it.")
@pytest.mark.unit
def test_the_step_is_measured_on_the_raw_spectrum_and_needs_twelve_db() -> None:
    below = int(17000 / _BIN_HZ)
    level = np.full(2049, -60.0)

    level[:below] = -47.5  # 12.5 dB
    assert step_cutoff(level, _RATE) is not None
    level[:below] = -48.5  # 11.5 dB
    assert step_cutoff(level, _RATE) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("The level just below a frequency is compared with the level just above it.")
@pytest.mark.unit
def test_only_the_middle_minute_of_a_long_signal_is_judged() -> None:
    full = _noise(60, None, 0.0, seed=2)
    cut = _noise(60, 17000, drop_db=16, seed=3)
    signal = np.concatenate([full, cut, full])

    found = cutoff_from_samples(signal, _RATE)

    assert found is not None
    assert abs(found - 17000) <= 300
    assert cutoff_from_samples(np.concatenate([cut, full, cut]), _RATE) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("The level just below a frequency is compared with the level just above it.")
@pytest.mark.unit
def test_a_short_or_silent_signal_is_not_judged() -> None:
    assert cutoff_from_samples(_noise(0.2, 17000, 16), _RATE) is None
    assert cutoff_from_samples(np.zeros(_RATE * 20, dtype=np.float32), _RATE) is None
    assert cutoff_from_samples(np.zeros(0, dtype=np.float32), _RATE) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("The sharp wall an encoder leaves is gone after a conversion to Opus, but most of the drop is not.")
@pytest.mark.unit
def test_the_cut_of_the_last_encoder_does_not_hide_an_earlier_lower_one() -> None:
    level = np.full(2049, -60.0)
    level[int(17000 / _BIN_HZ) :] = -76.0  # what is left of the source's cut
    only_last_encoder = np.full(2049, -60.0)
    for spectrum in (level, only_last_encoder):
        spectrum[int(20000 / _BIN_HZ) :] = -130.0  # the last encoder's own wall

    found = cutoff_from_level(level, _RATE)

    assert found is not None
    assert abs(found - 17000) <= 300
    last = cutoff_from_level(only_last_encoder, _RATE)
    assert last is not None
    assert abs(last - 20000) <= 300
