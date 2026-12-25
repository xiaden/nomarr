"""Converting real files: the lowpass finder, the transcoder, and reading the converted file back.

Proves, on files ffmpeg encodes here: a genuine lossless file shows no lowpass while one made from a
128 kbps MP3 does (an upconverted "fake lossless" file is caught), and a 320 kbps MP3's cutoff stays
above the bar; conversion goes straight from the source to Opus 160 (no lossless intermediate) and the
result decodes at the source's length; standard tags, MusicBrainz ids and cover art come across, the
file's own ``nom:`` tags are dropped (the database writes them), as are an M4A's container fields
(brand, iTunes gapless data) that ffmpeg copies as tags; ReplayGain becomes Opus R128 gain; and
Nomarr's tag reader reads the converted Opus file.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import TYPE_CHECKING, Any

import mutagen
import pytest
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TIT2, TPE1, TXXX
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from nomarr.components.conversion.audio_probe_comp import measure_cutoff_hz, probe_audio
from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.components.conversion.transcode_comp import TranscodeError, decode_problems, read_pictures, transcode

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI"),
]


# A picture ffmpeg cannot decode (its image data is damaged), as covers in real files can be.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="module")
def audio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Pink noise (content right up to 22 kHz) as WAV, real FLAC, MP3 128/320 and a FLAC made from the 128."""
    root = tmp_path_factory.mktemp("audio")
    noise = "anoisesrc=color=pink:amplitude=0.3:duration=20:sample_rate=44100"
    _ffmpeg("-f", "lavfi", "-i", noise, "-ac", "2", "-c:a", "pcm_s16le", str(root / "noise.wav"))
    _ffmpeg("-i", str(root / "noise.wav"), "-c:a", "flac", str(root / "real.flac"))
    _ffmpeg("-i", str(root / "noise.wav"), "-c:a", "libmp3lame", "-b:a", "128k", str(root / "n128.mp3"))
    _ffmpeg("-i", str(root / "noise.wav"), "-c:a", "libmp3lame", "-b:a", "320k", str(root / "n320.mp3"))
    _ffmpeg("-i", str(root / "n128.mp3"), "-c:a", "flac", str(root / "fake.flac"))
    return root


@pytest.mark.spec("20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag")
@pytest.mark.proves("A genuine lossless file, or a lossy file that keeps its top end, is not flagged.")
def test_a_genuine_lossless_file_has_no_lowpass(audio: Path) -> None:
    path = audio / "real.flac"
    assert measure_cutoff_hz(path, probe_audio(path)) is None


@pytest.mark.spec("20261224-131930-a-lossy-origin-shows-as-a-wall-in-the-spectrum-not-as-missing-treble")
@pytest.mark.proves(
    "Nomarr looks for the steepest drop in the long-term spectrum of a minute from the middle of the song"
)
def test_a_flac_made_from_a_128k_mp3_shows_the_mp3s_lowpass(audio: Path) -> None:
    path = audio / "fake.flac"
    cutoff = measure_cutoff_hz(path, probe_audio(path))

    assert cutoff is not None
    assert 15000 < cutoff < 18000


@pytest.mark.spec("20261224-131634-a-file-that-sounds-worse-than-its-format-suggests-is-recognised-and-flag")
@pytest.mark.proves("A genuine lossless file, or a lossy file that keeps its top end, is not flagged.")
def test_a_320k_mp3_keeps_its_top_end_above_the_bar(audio: Path) -> None:
    path = audio / "n320.mp3"
    cutoff = measure_cutoff_hz(path, probe_audio(path))

    assert cutoff is None or cutoff >= FormatPolicy().reacquire_cutoff_hz


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("Cover art and every text tag of the source are kept, with all their values")
def test_flac_converts_to_opus_160_with_tags_art_and_r128_gain(audio: Path, tmp_path: Path) -> None:
    source = tmp_path / "song.flac"
    shutil.copy(audio / "real.flac", source)
    flac = FLAC(str(source))
    flac["TITLE"] = "Song"
    flac["ARTIST"] = "Band"
    flac["MUSICBRAINZ_TRACKID"] = "mbid-1"
    flac["REPLAYGAIN_TRACK_GAIN"] = "-6.50 dB"
    flac["NOM_MOOD_STRICT"] = "happy"
    picture = Picture()
    picture.data, picture.mime, picture.type = _PNG, "image/png", 3
    flac.add_picture(picture)
    flac.save()
    dest = tmp_path / ".song.flac.nomarr-convert"

    converted = transcode(source, dest, probe_audio(source), FormatPolicy(), soxr=False)

    assert converted.codec == "opus"
    assert converted.sample_rate == 48000
    assert abs((converted.duration_seconds or 0) - 20.0) < 0.1
    tags = OggOpus(str(dest)).tags
    assert tags is not None
    assert tags["title"] == ["Song"]
    assert tags["artist"] == ["Band"]
    assert tags["musicbrainz_trackid"] == ["mbid-1"]
    assert tags["R128_TRACK_GAIN"] == [str(round((-6.5 - 5) * 256))]
    assert "replaygain_track_gain" not in tags
    assert not [key for key, _ in tags if key.lower().startswith(("nom_", "nom:"))]
    assert [p.data for p in read_pictures(dest)] == [_PNG]
    assert source.exists()  # the caller decides when the original goes


@pytest.mark.spec("20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself")
@pytest.mark.proves("The source's own nom: tags are not copied")
def test_an_mp3s_own_nom_tags_are_dropped_and_its_art_kept(audio: Path, tmp_path: Path) -> None:
    source = tmp_path / "song.mp3"
    shutil.copy(audio / "n320.mp3", source)
    id3 = ID3()
    id3.add(TIT2(encoding=3, text=["Mp3 Song"]))
    id3.add(TPE1(encoding=3, text=["Mp3 Band"]))
    id3.add(TXXX(encoding=3, desc="nom:mood-strict", text=["sad"]))
    id3.add(APIC(encoding=3, mime="image/png", type=3, desc="", data=_PNG))
    id3.save(str(source))
    dest = tmp_path / ".song.mp3.nomarr-convert"

    transcode(source, dest, probe_audio(source), FormatPolicy(), soxr=False)

    tags = OggOpus(str(dest)).tags
    assert tags is not None
    assert tags["title"] == ["Mp3 Song"]
    assert not [key for key, _ in tags if key.lower().startswith(("nom_", "nom:"))]
    assert [p.data for p in read_pictures(dest)] == [_PNG]


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("Known foreign container fields are removed")
def test_an_m4as_container_fields_do_not_become_opus_tags(audio: Path, tmp_path: Path) -> None:
    """ffmpeg copies an MP4's brand and iTunes gapless data as tags; they describe the old file."""
    source = tmp_path / "song.m4a"
    _ffmpeg("-i", str(audio / "noise.wav"), "-c:a", "aac", "-b:a", "256k", str(source))
    mp4 = MP4(str(source))
    if mp4.tags is None:
        mp4.add_tags()
    mp4_tags: Any = mp4.tags
    mp4_tags["\xa9nam"] = ["M4a Song"]
    mp4_tags["----:com.apple.iTunes:iTunSMPB"] = [MP4FreeForm(b" 00000000 00000840 000001C0 0000000000000000")]
    mp4_tags["----:com.apple.iTunes:iTunNORM"] = [MP4FreeForm(b" 00000000 00000000")]
    mp4_tags["----:com.apple.iTunes:MusicBrainz Album Id"] = [MP4FreeForm(b"album-1")]
    mp4.save()
    dest = tmp_path / ".song.m4a.nomarr-convert"

    transcode(source, dest, probe_audio(source), FormatPolicy(), soxr=False)

    tags = OggOpus(str(dest)).tags
    assert tags is not None
    assert tags["title"] == ["M4a Song"]
    keys = {key.lower() for key, _ in tags}
    assert not keys & {"major_brand", "minor_version", "compatible_brands", "itunsmpb", "itunnorm"}
    assert "language" not in keys  # the stream's "und" says nothing
    assert tags["MUSICBRAINZ_ALBUMID"] == ["album-1"]  # Vorbis comments' name for it, the one other programs read
    assert "musicbrainz album id" not in keys


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("any failed step leaves the original in place and no temporary file behind")
def test_a_failed_encode_leaves_no_temp_file(tmp_path: Path) -> None:
    source = tmp_path / "broken.flac"
    source.write_bytes(b"fLaC" + b"\x00" * 64)
    dest = tmp_path / ".broken.flac.nomarr-convert"
    audio = FormatPolicy()
    from nomarr.components.conversion.format_policy_comp import SourceAudio

    with pytest.raises(TranscodeError):
        transcode(source, dest, SourceAudio("flac", None, 44100, 2, duration_seconds=10.0), audio, soxr=False)
    assert not dest.exists()


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.proves("One message is not an error: the duplicate-timestamp note")
def test_timestamp_only_muxer_notes_do_not_fail_the_decode_check() -> None:
    # Spec: a converted file that decodes in full is not refused over ffmpeg's duplicate-timestamp
    # muxer note (a source with a broken tail of one-sample packets, 3OH!3 "HORNZ", 2026-12-20);
    # any other error output still is.
    note = (
        "[null @ 0x60464d459f40] Application provided invalid, non monotonically increasing dts to muxer"
        " in stream 0: 9839688 >= 9839688"
    )
    assert decode_problems(note + "\n") == ""
    assert decode_problems(note + "\n[opus @ 0x1] Error decoding packet\n") == "[opus @ 0x1] Error decoding packet"


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("Cover art and every text tag of the source are kept, with all their values")
def test_several_pictures_without_a_description_all_reach_an_mp3(audio: Path, tmp_path: Path) -> None:
    """ID3 keys a picture by its description: front and back covers with none must both survive."""
    source = tmp_path / "song.flac"
    shutil.copy(audio / "real.flac", source)
    flac = FLAC(str(source))
    for kind, data in ((3, _PNG), (4, _PNG + b"\x00")):
        picture = Picture()
        picture.data, picture.mime, picture.type, picture.desc = data, "image/png", kind, ""
        flac.add_picture(picture)
    flac.save()
    dest = tmp_path / ".song.flac.nomarr-convert"

    transcode(source, dest, probe_audio(source), FormatPolicy(target="mp3", target_kbps=192), soxr=False)

    assert sorted(p.type for p in read_pictures(dest)) == [3, 4]


@pytest.mark.spec("20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c")
@pytest.mark.proves("A song whose cover art cannot be read is not converted.")
def test_a_source_whose_cover_art_cannot_be_read_is_not_converted(
    audio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Converting would delete the original and its art: the art read must fail the conversion instead."""
    source = tmp_path / "song.flac"
    shutil.copy(audio / "real.flac", source)
    dest = tmp_path / ".song.flac.nomarr-convert"

    def unreadable(_path: str) -> None:
        raise OSError("stale file handle")

    real_file = mutagen.File
    monkeypatch.setattr(
        "nomarr.components.conversion.transcode_comp.mutagen.File",
        lambda path, *a, **k: unreadable(path) if str(path) == str(source) else real_file(path, *a, **k),
    )

    with pytest.raises(TranscodeError, match="cover art"):
        transcode(source, dest, probe_audio(source), FormatPolicy(), soxr=False)
    assert not dest.exists()


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.proves("The check runs on the finished file, after its tags and cover art are in it")
@pytest.mark.parametrize("target", ["opus", "aac", "mp3", "flac"])
def test_the_one_check_runs_after_the_finishing_write_and_catches_what_it_breaks(
    audio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    # Spec: a write after the encode that cuts the file short is caught, also in an MP3, whose header
    # still states the full length: the check runs last, once.
    from nomarr.components.conversion import transcode_comp

    order: list[str] = []
    real_verify = transcode_comp._verify

    def verify(*args: Any, **kwargs: Any) -> Any:
        order.append("verify")
        return real_verify(*args, **kwargs)

    def finish(path: Path) -> None:
        order.append("finish")
        data = path.read_bytes()
        path.write_bytes(data[: len(data) // 2])

    monkeypatch.setattr(transcode_comp, "_verify", verify)
    dest = tmp_path / "out.nomarr-convert"

    with pytest.raises(TranscodeError):
        transcode(
            audio / "real.flac",
            dest,
            probe_audio(audio / "real.flac"),
            FormatPolicy(target=target),
            soxr=False,
            finish=finish,
        )

    assert order == ["finish", "verify"]
    assert not dest.exists()


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.proves(
    "An encoder can end without an error and leave a broken file, and so can writing tags or cover art."
)
def test_an_unreadable_encoder_result_is_a_transcode_error_not_a_mutagen_one(
    audio: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nomarr.components.conversion import transcode_comp

    monkeypatch.setattr(transcode_comp, "_encode", lambda _s, dest, *_a, **_k: dest.write_bytes(b"not audio at all"))
    dest = tmp_path / "out.nomarr-convert"

    with pytest.raises(TranscodeError, match="unreadable"):
        transcode(audio / "real.flac", dest, probe_audio(audio / "real.flac"), FormatPolicy(), soxr=False)
    assert not dest.exists()


@pytest.mark.spec("20261221-061019-format-conversion-follows-a-probe-verified-loss-aware-policy-and-preserv")
@pytest.mark.proves("a cover that ffmpeg cannot decode was already so in the source and does not stop the conversion")
@pytest.mark.parametrize("target", ["opus", "aac", "mp3", "flac"])
def test_a_cover_ffmpeg_cannot_decode_does_not_stop_the_conversion(audio: Path, tmp_path: Path, target: str) -> None:
    source = tmp_path / "song.flac"
    shutil.copy(audio / "real.flac", source)
    flac = FLAC(str(source))
    picture = Picture()
    picture.data, picture.mime, picture.type = _PNG, "image/png", 3
    flac.add_picture(picture)
    flac.save()
    dest = tmp_path / "out.nomarr-convert"

    transcode(source, dest, probe_audio(source), FormatPolicy(target=target), soxr=False)

    assert [p.data for p in read_pictures(dest)] == [_PNG]
