"""Format conversion rules: what gets converted, what is left alone, and what is flagged for re-acquiring.

Proves the agreed rules: everything becomes the target (Opus 160 VBR by default) except files already in
it; a lossy source is never turned into a lossless file; lossless and lossy sources can each be kept, and
lossy sources under a bitrate kept; a source is flagged when it is worse than the target carries (a lossy
bitrate under its codec's bar, a sample rate or a brick-wall lowpass under the cutoff bar) and still
converted; a lossy source above its bar is not flagged.
"""

from __future__ import annotations

import pytest

from nomarr.components.conversion.format_policy_comp import (
    FormatPolicy,
    SourceAudio,
    decide,
    estimate_source,
    reacquire_reason,
    target_paths,
)


def _audio(codec: str, kbps: int | None = None, rate: int = 44100, channels: int = 2) -> SourceAudio:
    return SourceAudio(codec=codec, bitrate_kbps=kbps, sample_rate=rate, channels=channels)


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.parametrize("codec", ["flac", "alac", "pcm_s16le", "wavpack", "mp3", "aac", "vorbis"])
@pytest.mark.proves("Conversion uses the configured target codec/bitrate")
def test_every_source_not_already_opus_converts_to_opus_160(codec: str) -> None:
    decision = decide(_audio(codec, 128 if codec in ("mp3", "aac", "vorbis") else None), FormatPolicy())

    assert decision.action == "convert"
    assert decision.reason == "to Opus 160k"


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("do not re-encode files already in the target codec")
def test_opus_sources_are_left_alone_whatever_their_bitrate() -> None:
    assert decide(_audio("opus", 256), FormatPolicy()).action == "skip"
    assert decide(_audio("opus", 64), FormatPolicy()).reason == "already Opus"


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("do not convert lossy sources to a lossless target")
def test_a_lossy_source_is_never_converted_to_flac() -> None:
    decision = decide(_audio("mp3", 320), FormatPolicy(target="flac"))

    assert decision.action == "skip"
    assert "would only be bigger" in decision.reason


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("respect the configured lossless/lossy conversion and low-bitrate skip choices")
def test_lossless_and_lossy_sources_can_each_be_kept() -> None:
    assert decide(_audio("flac"), FormatPolicy(convert_lossless=False)).action == "skip"
    assert decide(_audio("mp3", 320), FormatPolicy(convert_lossy=False)).action == "skip"
    assert decide(_audio("flac"), FormatPolicy(convert_lossy=False)).action == "convert"


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("respect the configured lossless/lossy conversion and low-bitrate skip choices")
def test_lossy_sources_under_the_keep_bitrate_stay_as_they_are() -> None:
    policy = FormatPolicy(skip_lossy_below_kbps=192)

    assert decide(_audio("mp3", 128), policy).action == "skip"
    assert decide(_audio("mp3", 256), policy).action == "convert"


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("A source judged below the configured quality bars must be marked for re-acquisition with a reason")
def test_lossy_sources_under_their_codecs_bar_are_flagged_and_still_converted() -> None:
    policy = FormatPolicy()
    mp3_128 = _audio("mp3", 128)

    assert reacquire_reason(mp3_128, None, policy) == "mp3 under 224k"
    assert decide(mp3_128, policy).action == "convert"
    assert reacquire_reason(_audio("aac", 160), None, policy) == "aac under 192k"
    assert reacquire_reason(_audio("wmav2", 192), None, policy) == "wmav2 under 256k"  # the "other" bar


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("is flagged for its bitrate only when its average is under 0.7 of the target bitrate")
def test_a_file_in_the_target_codec_is_not_flagged_for_the_low_average_of_variable_bitrate() -> None:
    """Spec: an Opus 160k encode of simple music averages well under 160k and is as good as the target.

    Measured on a 46,000-song library: 5,487 of 45,802 files encoded at 160k average under it.
    """
    policy = FormatPolicy()  # Opus 160k, opus bar 160
    assert reacquire_reason(_audio("opus", 135, rate=48000), None, policy) is None
    # Spec: an Opus file no 160k encode would give is still flagged, and the reason names the bar used.
    assert reacquire_reason(_audio("opus", 96, rate=48000), None, policy) == "opus under 112k"
    # Spec: only the target's own codec gets the lower bar, and only when it varies its bitrate.
    mp3_target = FormatPolicy(target="mp3")
    assert reacquire_reason(_audio("mp3", 128), None, mp3_target) == "mp3 under 224k"
    assert reacquire_reason(_audio("opus", 135, rate=48000), None, mp3_target) == "opus under 160k"
    # Spec: a bar the user set lower still counts.
    assert reacquire_reason(_audio("opus", 96, rate=48000), None, FormatPolicy(reacquire_kbps={"opus": 64})) is None


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.unit
@pytest.mark.proves("A source judged below the configured quality bars must be marked for re-acquisition with a reason")
def test_a_lossy_source_above_its_bar_is_not_flagged() -> None:
    assert reacquire_reason(_audio("mp3", 320), 20000, FormatPolicy()) is None
    assert reacquire_reason(_audio("aac", 256), None, FormatPolicy()) is None


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("A source judged below the configured quality bars must be marked for re-acquisition with a reason")
def test_a_lossless_file_with_a_lossy_lowpass_is_flagged() -> None:
    assert reacquire_reason(_audio("flac"), 16000, FormatPolicy()) == "lowpass under 19 kHz"
    assert reacquire_reason(_audio("flac"), None, FormatPolicy()) is None
    assert reacquire_reason(_audio("flac"), 21000, FormatPolicy()) is None


@pytest.mark.spec("20261221-061057-conversion-records-preserve-original-source-and-explicit-re-acquisition-")
@pytest.mark.unit
@pytest.mark.proves("A source judged below the configured quality bars must be marked for re-acquisition with a reason")
def test_a_low_sample_rate_is_flagged_and_the_cutoff_checks_can_be_turned_off() -> None:
    assert reacquire_reason(_audio("flac", rate=32000), None, FormatPolicy()) == "sample rate under 38 kHz"
    assert reacquire_reason(_audio("flac", rate=32000), 15000, FormatPolicy(reacquire_cutoff_hz=0)) is None


@pytest.mark.spec("20261221-061019-format-curation-offers-a-bounded-dry-run-plan-and-explicit-conversion-co")
@pytest.mark.unit
@pytest.mark.proves("Planning must not open or modify audio files")
def test_the_dry_run_tells_alac_from_aac_by_bitrate() -> None:
    assert estimate_source("a/b.m4a", 30_000_000, 240.0).codec == "alac"
    aac = estimate_source("a/b.m4a", 7_680_000, 240.0)
    assert (aac.codec, aac.bitrate_kbps) == ("aac", 256)


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.unit
@pytest.mark.proves("stored in the same folder under the same name with the target format's extension")
def test_the_converted_file_keeps_its_folder_and_name() -> None:
    assert target_paths("/music/A/01. Song.flac", "A/01. Song.flac", FormatPolicy()) == (
        "/music/A/01. Song.opus",
        "A/01. Song.opus",
    )
