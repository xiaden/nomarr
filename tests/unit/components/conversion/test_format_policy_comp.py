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
    parse_reacquire_kbps,
    reacquire_reason,
    source_label,
    target_paths,
)


def _audio(codec: str, kbps: int | None = None, rate: int = 44100, channels: int = 2) -> SourceAudio:
    return SourceAudio(codec=codec, bitrate_kbps=kbps, sample_rate=rate, channels=channels)


@pytest.mark.unit
@pytest.mark.parametrize("codec", ["flac", "alac", "pcm_s16le", "wavpack", "mp3", "aac", "vorbis"])
def test_every_source_not_already_opus_converts_to_opus_160(codec: str) -> None:
    decision = decide(_audio(codec, 128 if codec in ("mp3", "aac", "vorbis") else None), FormatPolicy())

    assert decision.action == "convert"
    assert decision.reason == "to Opus 160k"


@pytest.mark.unit
def test_opus_sources_are_left_alone_whatever_their_bitrate() -> None:
    assert decide(_audio("opus", 256), FormatPolicy()).action == "skip"
    assert decide(_audio("opus", 64), FormatPolicy()).reason == "already Opus"


@pytest.mark.unit
def test_a_lossy_source_is_never_converted_to_flac() -> None:
    decision = decide(_audio("mp3", 320), FormatPolicy(target="flac"))

    assert decision.action == "skip"
    assert "would only be bigger" in decision.reason


@pytest.mark.unit
def test_lossless_and_lossy_sources_can_each_be_kept() -> None:
    assert decide(_audio("flac"), FormatPolicy(convert_lossless=False)).action == "skip"
    assert decide(_audio("mp3", 320), FormatPolicy(convert_lossy=False)).action == "skip"
    assert decide(_audio("flac"), FormatPolicy(convert_lossy=False)).action == "convert"


@pytest.mark.unit
def test_lossy_sources_under_the_keep_bitrate_stay_as_they_are() -> None:
    policy = FormatPolicy(skip_lossy_below_kbps=192)

    assert decide(_audio("mp3", 128), policy).action == "skip"
    assert decide(_audio("mp3", 256), policy).action == "convert"


@pytest.mark.unit
def test_lossy_sources_under_their_codecs_bar_are_flagged_and_still_converted() -> None:
    policy = FormatPolicy()
    mp3_128 = _audio("mp3", 128)

    assert reacquire_reason(mp3_128, None, policy) == "mp3 under 224k"
    assert decide(mp3_128, policy).action == "convert"
    assert reacquire_reason(_audio("aac", 160), None, policy) == "aac under 192k"
    assert reacquire_reason(_audio("wmav2", 192), None, policy) == "wmav2 under 256k"  # the "other" bar


@pytest.mark.unit
def test_a_lossy_source_above_its_bar_is_not_flagged() -> None:
    assert reacquire_reason(_audio("mp3", 320), 20000, FormatPolicy()) is None
    assert reacquire_reason(_audio("aac", 256), None, FormatPolicy()) is None


@pytest.mark.unit
def test_a_lossless_file_with_a_lossy_lowpass_is_flagged() -> None:
    assert reacquire_reason(_audio("flac"), 16000, FormatPolicy()) == "lowpass under 19 kHz"
    assert reacquire_reason(_audio("flac"), None, FormatPolicy()) is None
    assert reacquire_reason(_audio("flac"), 21000, FormatPolicy()) is None


@pytest.mark.unit
def test_a_low_sample_rate_is_flagged_and_the_cutoff_checks_can_be_turned_off() -> None:
    assert reacquire_reason(_audio("flac", rate=32000), None, FormatPolicy()) == "sample rate under 38 kHz"
    assert reacquire_reason(_audio("flac", rate=32000), 15000, FormatPolicy(reacquire_cutoff_hz=0)) is None


@pytest.mark.unit
def test_source_label_describes_the_original() -> None:
    assert source_label(_audio("mp3", 128), 16000) == "mp3 128k 44.1kHz, lowpass 16.0kHz"
    lossless = SourceAudio(codec="flac", bitrate_kbps=900, sample_rate=96000, channels=6, bits_per_sample=24)
    assert source_label(lossless, None) == "flac 24-bit 96kHz, 6ch"


@pytest.mark.unit
def test_the_dry_run_tells_alac_from_aac_by_bitrate() -> None:
    assert estimate_source("a/b.m4a", 30_000_000, 240.0).codec == "alac"
    aac = estimate_source("a/b.m4a", 7_680_000, 240.0)
    assert (aac.codec, aac.bitrate_kbps) == ("aac", 256)


@pytest.mark.unit
def test_the_converted_file_keeps_its_folder_and_name() -> None:
    assert target_paths("/music/A/01. Song.flac", "A/01. Song.flac", FormatPolicy()) == (
        "/music/A/01. Song.opus",
        "A/01. Song.opus",
    )


@pytest.mark.unit
def test_bad_settings_are_refused() -> None:
    with pytest.raises(ValueError, match="codec:kbps"):
        parse_reacquire_kbps("mp3 224")
    with pytest.raises(ValueError, match="Unknown target"):
        FormatPolicy(target="wma")
    with pytest.raises(ValueError, match="outside"):
        FormatPolicy(target_kbps=8)
    assert parse_reacquire_kbps("MP3:224; other:256") == {"mp3": 224, "other": 256}
