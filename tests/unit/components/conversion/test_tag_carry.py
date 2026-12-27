"""Converting a song carries every text tag of the source into the new format.

Proves, on files ffmpeg encodes here: a richly tagged FLAC, Opus, Ogg Vorbis, M4A (ALAC), MP4 (AAC)
or MP3 converts to Opus, AAC, MP3 and FLAC with every tag and every value of it, under the names
the target format has for them, and Nomarr's reader reads the same song from the result; a tag
that is missing from the finished file fails the conversion; ReplayGain turns into Opus R128
gain and back; comments and lyrics keep their descriptions; what describes the old
encoding is left out; and a source with no tags, or odd ones, converts too.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import TYPE_CHECKING, Any

import mutagen
import pytest
from mutagen.flac import FLAC
from mutagen.id3 import COMM, ID3, TDAT, TIT2, TORY, TRCK, TXXX, TYER, UFID, USLT, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from nomarr.components.conversion.audio_probe_comp import probe_audio
from nomarr.components.conversion.format_policy_comp import FormatPolicy
from nomarr.components.conversion.tag_carry_comp import missing_tags, read_tags, tags_for_codec
from nomarr.components.conversion.transcode_comp import TranscodeError, transcode
from nomarr.components.library.metadata_extraction_comp import extract_metadata
from nomarr.helpers.constants.musicbrainz import MB_RECORDING_TAG
from nomarr.helpers.dto.path_dto import LibraryPath

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI"),
]

_SPEC = "20261222-034755-converting-or-relocating-audio-keeps-each-file-and-its-database-record-c"
_KEPT = "Cover art and every text tag of the source are kept, with all their values"
_NAMES = "under the names the new format has for them: dates, recording and release identifiers, sort names, and fields only one program uses"
_MISSING = "When a tag is missing from the finished file, the conversion fails and the original stays."
_LEFT_OUT = "What describes the old file's encoding or container is left out."

_REC = "11111111-1111-4111-8111-111111111111"
_ARTIST_IDS = ["22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333"]
_RELEASE = "44444444-4444-4444-8444-444444444444"
# The tags of the fixture song, under the canonical (Vorbis) names, with several values where a song has them.
_RICH: dict[str, list[str]] = {
    "TITLE": ["T"],
    "ARTIST": ["A; B"],
    "ARTISTS": ["A", "B"],
    "ALBUM": ["Al"],
    "ALBUMARTIST": ["AA"],
    "DATE": ["2010-02-03"],
    "ORIGINALDATE": ["1983-06-07"],
    "ORIGINALYEAR": ["1983"],
    "GENRE": ["Rock", "Pop"],
    "TRACKNUMBER": ["3"],
    "TRACKTOTAL": ["12"],
    "DISCNUMBER": ["1"],
    "DISCTOTAL": ["2"],
    "COMPOSER": ["Co"],
    "LYRICIST": ["Ly"],
    "CONDUCTOR": ["Cd"],
    "COMMENT": ["hi"],
    "LYRICS": ["la la"],
    "LABEL": ["Lab"],
    "CATALOGNUMBER": ["CAT1"],
    "BARCODE": ["123"],
    "ISRC": ["USRC17607839"],
    "BPM": ["120"],
    "COMPILATION": ["1"],
    "COPYRIGHT": ["(c)"],
    "MOOD": ["Happy"],
    "MEDIA": ["CD"],
    "ARTISTSORT": ["A, s"],
    "ALBUMARTISTSORT": ["AA, s"],
    "TITLESORT": ["Ts"],
    "ALBUMSORT": ["As"],
    "COMPOSERSORT": ["Cs"],
    "RELEASETYPE": ["album"],
    "RELEASESTATUS": ["official"],
    "RELEASECOUNTRY": ["GB"],
    "MUSICBRAINZ_TRACKID": [_REC],
    "MUSICBRAINZ_ALBUMID": [_RELEASE],
    "MUSICBRAINZ_ARTISTID": _ARTIST_IDS,
    "ACOUSTID_ID": ["ac1"],
    "REPLAYGAIN_TRACK_GAIN": ["-7.00 dB"],
    "REPLAYGAIN_TRACK_PEAK": ["0.98"],
    "MYCUSTOM": ["mine", "yours"],
}
# ID3 frames and MP4 atoms of the tags that have their own; everything else is a TXXX frame or an iTunes atom.
_ID3_FRAMES = {
    "TITLE": "TIT2",
    "ARTIST": "TPE1",
    "ALBUM": "TALB",
    "ALBUMARTIST": "TPE2",
    "DATE": "TDRC",
    "ORIGINALDATE": "TDOR",
    "GENRE": "TCON",
    "COMPOSER": "TCOM",
    "LYRICIST": "TEXT",
    "CONDUCTOR": "TPE3",
    "LABEL": "TPUB",
    "ISRC": "TSRC",
    "BPM": "TBPM",
    "COMPILATION": "TCMP",
    "COPYRIGHT": "TCOP",
    "MOOD": "TMOO",
    "MEDIA": "TMED",
    "ARTISTSORT": "TSOP",
    "ALBUMARTISTSORT": "TSO2",
    "TITLESORT": "TSOT",
    "ALBUMSORT": "TSOA",
    "COMPOSERSORT": "TSOC",
}
_ID3_DESCS = {
    "RELEASETYPE": "MusicBrainz Album Type",
    "RELEASESTATUS": "MusicBrainz Album Status",
    "RELEASECOUNTRY": "MusicBrainz Album Release Country",
    "MUSICBRAINZ_ALBUMID": "MusicBrainz Album Id",
    "MUSICBRAINZ_ARTISTID": "MusicBrainz Artist Id",
    "ACOUSTID_ID": "Acoustid Id",
}
_MP4_ATOMS = {
    "TITLE": "\xa9nam",
    "ARTIST": "\xa9ART",
    "ALBUM": "\xa9alb",
    "ALBUMARTIST": "aART",
    "DATE": "\xa9day",
    "GENRE": "\xa9gen",
    "COMPOSER": "\xa9wrt",
    "COMMENT": "\xa9cmt",
    "LYRICS": "\xa9lyr",
    "COPYRIGHT": "cprt",
    "ARTISTSORT": "soar",
    "ALBUMARTISTSORT": "soaa",
    "TITLESORT": "sonm",
    "ALBUMSORT": "soal",
    "COMPOSERSORT": "soco",
}
_FORMATS = {  # name: (file name, ffmpeg encoder arguments)
    "flac": ("s.flac", ["-c:a", "flac"]),
    "opus": ("s.opus", ["-c:a", "libopus"]),
    "ogg": ("s.ogg", ["-c:a", "libvorbis"]),
    "m4a": ("s.m4a", ["-c:a", "alac"]),
    "mp4": ("s.mp4", ["-c:a", "aac"]),
    "mp3": ("s.mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
}
_TARGETS = {"opus": "opus", "aac": "m4a", "mp3": "mp3", "flac": "flac"}  # policy target: file extension


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="module")
def blank(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Two seconds of noise, without tags, in each source format."""
    root = tmp_path_factory.mktemp("blank")
    files: dict[str, Path] = {}
    for fmt, (name, args) in _FORMATS.items():
        _ffmpeg("-f", "lavfi", "-i", "anoisesrc=d=2:a=0.1:r=44100", "-ac", "2", *args, str(root / name))
        files[fmt] = root / name
    return files


def _tag_source(fmt: str, path: Path, tags: dict[str, list[str]]) -> None:
    """Write *tags* into *path* with the names that format's own programs (Picard) give them."""
    if fmt in ("flac", "opus", "ogg"):
        audio: Any = {"flac": FLAC, "opus": OggOpus, "ogg": OggVorbis}[fmt](str(path))
        if audio.tags is None:
            audio.add_tags()
        audio.update(tags)
        audio.save()
    elif fmt in ("m4a", "mp4"):
        audio = MP4(str(path))
        if audio.tags is None:
            audio.add_tags()
        for name, values in tags.items():
            if name in _MP4_ATOMS:
                audio[_MP4_ATOMS[name]] = values
            elif name not in ("TRACKNUMBER", "TRACKTOTAL", "DISCNUMBER", "DISCTOTAL", "BPM", "COMPILATION"):
                key = {"MUSICBRAINZ_TRACKID": "MusicBrainz Track Id", **_ID3_DESCS}.get(name, name)
                audio[f"----:com.apple.iTunes:{key}"] = [MP4FreeForm(v.encode()) for v in values]
        audio["trkn"] = [(int(tags["TRACKNUMBER"][0]), int(tags["TRACKTOTAL"][0]))]
        audio["disk"] = [(int(tags["DISCNUMBER"][0]), int(tags["DISCTOTAL"][0]))]
        audio["tmpo"] = [int(tags["BPM"][0])]
        audio["cpil"] = True
        audio.save()
    else:
        id3 = ID3()
        for name, values in tags.items():
            if name in _ID3_FRAMES:
                id3.add(mutagen.id3.Frames[_ID3_FRAMES[name]](encoding=3, text=values))
            elif name == "COMMENT":
                id3.add(COMM(encoding=3, lang="eng", desc="", text=values))
            elif name == "LYRICS":
                id3.add(USLT(encoding=3, lang="eng", desc="", text=values[0]))
            elif name == "MUSICBRAINZ_TRACKID":
                id3.add(UFID(owner="http://musicbrainz.org", data=values[0].encode()))
            elif name not in ("TRACKNUMBER", "TRACKTOTAL", "DISCNUMBER", "DISCTOTAL"):
                id3.add(TXXX(encoding=3, desc=_ID3_DESCS.get(name, name), text=values))
        id3.add(TRCK(encoding=3, text=["3/12"]))
        id3.add(mutagen.id3.TPOS(encoding=3, text=["1/2"]))
        id3.save(str(path), v2_version=4)


def _song(path: Path) -> LibraryPath:
    return LibraryPath(relative=path.name, absolute=path.resolve(), library_id="x", status="valid")


def _read(path: Path) -> dict[str, Any]:
    meta = extract_metadata(_song(path))
    return {
        **{k: meta[k] for k in ("title", "artist", "artists", "album", "genre", "year", "isrc")},
        "recording_id": meta["musicbrainz"].get(MB_RECORDING_TAG),
    }


def _convert(source: Path, target: str, tmp_path: Path, **kwargs: Any) -> Path:
    dest = tmp_path / f"out.{_TARGETS[target]}"
    transcode(source, dest, probe_audio(source), FormatPolicy(target=target), soxr=False, **kwargs)
    return dest


def _native_names(dest: Path, target: str) -> set[str]:
    audio: Any = mutagen.File(str(dest))
    if target == "aac":
        return set(audio.tags)
    if target == "mp3":
        return set(audio.tags)
    return {k.upper() for k in audio.tags.keys()}  # noqa: SIM118


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", list(_TARGETS))
@pytest.mark.parametrize("fmt", list(_FORMATS))
def test_every_tag_and_value_survives_each_conversion(
    blank: dict[str, Path], tmp_path: Path, fmt: str, target: str
) -> None:
    source = tmp_path / _FORMATS[fmt][0]
    shutil.copy(blank[fmt], source)
    _tag_source(fmt, source, _RICH)
    before = _read(source)

    dest = _convert(source, target, tmp_path)

    found, _ = read_tags(dest)
    assert missing_tags(tags_for_codec(_RICH, target), found) == []
    assert _read(dest) == before
    assert before["year"] == 1983
    assert before["recording_id"] == [_REC]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_NAMES)
@pytest.mark.parametrize(
    ("target", "present"),
    [
        (
            "aac",
            {
                f"----:com.apple.iTunes:{name}"
                for name in (
                    "ORIGINALDATE",
                    "ISRC",
                    "LABEL",
                    "MusicBrainz Track Id",
                    "MusicBrainz Album Id",
                    "Acoustid Id",
                )
            },
        ),
        ("mp3", {"TDOR", "TSRC", "TPUB", "UFID:http://musicbrainz.org", "TXXX:MusicBrainz Album Id"}),
        ("flac", {"ORIGINALDATE", "ISRC", "LABEL", "MUSICBRAINZ_TRACKID", "MUSICBRAINZ_ALBUMID"}),
        ("opus", {"ORIGINALDATE", "ISRC", "LABEL", "MUSICBRAINZ_TRACKID", "MUSICBRAINZ_ALBUMID"}),
    ],
)
def test_dates_and_identifiers_get_the_names_the_target_has_for_them(
    blank: dict[str, Path], tmp_path: Path, target: str, present: set[str]
) -> None:
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    _tag_source("flac", source, _RICH)

    dest = _convert(source, target, tmp_path)

    assert present <= _native_names(dest, target)


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves("under the names the new format has for them")
def test_a_foreign_spelling_of_a_name_in_a_flac_is_renamed_unless_the_right_name_holds_another_value(
    blank: dict[str, Path], tmp_path: Path
) -> None:
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    flac = FLAC(str(source))
    flac["MusicBrainz Album Id"] = [_RELEASE]
    flac["MusicBrainz Artist Id"] = [_ARTIST_IDS[0]]
    flac["MUSICBRAINZ_ARTISTID"] = [_ARTIST_IDS[1]]
    flac.save()

    dest = _convert(source, "opus", tmp_path)

    tags = OggOpus(str(dest)).tags
    assert tags is not None
    assert tags["MUSICBRAINZ_ALBUMID"] == [_RELEASE]
    assert "musicbrainz album id" not in {k.lower() for k in tags.keys()}  # noqa: SIM118
    assert tags["MUSICBRAINZ_ARTISTID"] == [_ARTIST_IDS[1]]  # the other value keeps its own name
    assert tags["MusicBrainz Artist Id"] == [_ARTIST_IDS[0]]


def _delete_isrc(path: Path) -> None:
    audio: Any = mutagen.File(str(path))
    if isinstance(audio, MP4):
        del audio.tags["----:com.apple.iTunes:ISRC"]
    elif isinstance(audio.tags, ID3):
        audio.tags.delall("TSRC")
    else:
        del audio.tags["ISRC"]
    audio.save()


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_MISSING)
@pytest.mark.parametrize("target", list(_TARGETS))
def test_a_tag_that_disappears_in_the_finishing_step_fails_the_conversion(
    blank: dict[str, Path], tmp_path: Path, target: str
) -> None:
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    _tag_source("flac", source, _RICH)
    dest = tmp_path / f"out.{_TARGETS[target]}"

    with pytest.raises(TranscodeError) as caught:
        transcode(source, dest, probe_audio(source), FormatPolicy(target=target), soxr=False, finish=_delete_isrc)

    assert caught.value.reason == "the converted file lost some of the original's tags"
    assert "/" not in caught.value.reason
    assert not dest.exists()
    assert source.exists()


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_MISSING)
def test_the_finishing_step_may_change_the_curated_fields(blank: dict[str, Path], tmp_path: Path) -> None:
    """Title, artist, artists, album and genre are the ones the caller writes on purpose."""
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    _tag_source("flac", source, _RICH)

    def curate(path: Path) -> None:
        audio: Any = OggOpus(str(path))
        audio.tags["GENRE"] = ["Jazz"]
        del audio.tags["ARTISTS"]
        audio.tags["TITLE"] = ["New"]
        audio.save()

    dest = _convert(source, "opus", tmp_path, finish=curate)

    tags: Any = OggOpus(str(dest)).tags
    assert tags["GENRE"] == ["Jazz"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_numbers_and_flags_are_compared_by_meaning() -> None:
    expected = {
        "TRACKNUMBER": ["3"],
        "TRACKTOTAL": ["12"],
        "BPM": ["120"],
        "COMPILATION": ["1"],
        "DATE": ["2010-02-03"],
    }
    found = {
        "TRACKNUMBER": ["03"],
        "TOTALTRACKS": ["12"],
        "BPM": ["120.4"],
        "COMPILATION": ["true"],
        "date": ["2010-02-03"],
    }
    assert missing_tags(expected, found) == []
    assert missing_tags(expected, {**found, "DATE": ["2010"], "date": ["2010"]}) == ["DATE"]
    assert missing_tags(expected, {k: v for k, v in found.items() if k != "TOTALTRACKS"}) == ["TRACKTOTAL"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_id3v23_dates_come_across_as_full_dates(blank: dict[str, Path], tmp_path: Path) -> None:
    """TYER, TDAT and TORY are v2.3; the dates must reach the new file whole."""
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    id3 = ID3()
    id3.add(TIT2(encoding=1, text=["T"]))
    id3.add(TYER(encoding=1, text=["2010"]))
    id3.add(TDAT(encoding=1, text=["0302"]))
    id3.add(TORY(encoding=1, text=["1983"]))
    id3.save(str(source), v2_version=3)

    dest = _convert(source, "flac", tmp_path)

    tags = FLAC(str(dest)).tags
    assert tags is not None
    assert tags["DATE"] == ["2010-02-03"]
    assert tags["ORIGINALDATE"] == ["1983"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_replaygain_becomes_opus_r128_gain_and_back(blank: dict[str, Path], tmp_path: Path) -> None:
    flac = tmp_path / "s.flac"
    shutil.copy(blank["flac"], flac)
    _tag_source("flac", flac, {**_RICH, "REPLAYGAIN_ALBUM_GAIN": ["-6.00 dB"]})

    opus = _convert(flac, "opus", tmp_path)
    tags = OggOpus(str(opus)).tags
    assert tags is not None
    assert tags["R128_TRACK_GAIN"] == [str(round((-7.0 - 5) * 256))]
    assert tags["R128_ALBUM_GAIN"] == [str(round((-6.0 - 5) * 256))]
    assert not [k for k in tags.keys() if k.upper().startswith("REPLAYGAIN")]  # noqa: SIM118

    back_dir = tmp_path / "back"
    back_dir.mkdir()
    for target in ("flac", "mp3", "aac"):
        out = _convert(opus, target, back_dir)
        found, _ = read_tags(out)
        assert found["REPLAYGAIN_TRACK_GAIN"] == ["-7.00 dB"]
        assert found["REPLAYGAIN_ALBUM_GAIN"] == ["-6.00 dB"]
        assert not [k for k in found if k.upper().startswith("R128")]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_an_opus_files_r128_gain_stays_in_an_opus_file(blank: dict[str, Path], tmp_path: Path) -> None:
    source = tmp_path / "s.opus"
    shutil.copy(blank["opus"], source)
    opus = OggOpus(str(source))
    opus["R128_TRACK_GAIN"] = ["-1500"]
    opus.save()

    out = tmp_path / "out"
    out.mkdir()
    dest = _convert(source, "opus", out)

    tags: Any = OggOpus(str(dest)).tags
    assert tags["R128_TRACK_GAIN"] == ["-1500"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", ["mp3", "flac", "aac"])
def test_comments_and_lyrics_keep_their_descriptions_and_every_text(
    blank: dict[str, Path], tmp_path: Path, target: str
) -> None:
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    id3 = ID3()
    id3.add(COMM(encoding=3, lang="eng", desc="", text=["plain", "second"]))
    id3.add(COMM(encoding=3, lang="deu", desc="Note", text=["deutsch"]))
    id3.add(COMM(encoding=3, lang="eng", desc="Note", text=["english"]))
    id3.add(USLT(encoding=3, lang="eng", desc="", text="la la"))
    id3.add(USLT(encoding=3, lang="deu", desc="Trans", text="lala"))
    id3.save(str(source), v2_version=4)
    before, _ = read_tags(source)
    assert before == {
        "COMMENT": ["plain", "second"],
        "COMMENT:Note": ["deutsch", "english"],
        "LYRICS": ["la la"],
        "LYRICS:Trans": ["lala"],
    }

    dest = _convert(source, target, tmp_path)

    found, _ = read_tags(dest)
    assert missing_tags(before, found) == []
    if target == "mp3":
        assert {"COMM::eng", "COMM:Note:eng", "USLT::eng", "USLT:Trans:eng"} <= set(ID3(str(dest)))


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_LEFT_OUT)
def test_what_describes_the_old_encoding_is_left_out(blank: dict[str, Path], tmp_path: Path) -> None:
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    id3 = ID3()
    id3.add(TIT2(encoding=3, text=["T"]))
    id3.add(TXXX(encoding=3, desc="nom:mood-strict", text=["sad"]))
    id3.add(TXXX(encoding=3, desc="iTunSMPB", text=[" 00000000 00000840"]))
    id3.add(TXXX(encoding=3, desc="language", text=["und"]))
    id3.add(TXXX(encoding=3, desc="ENCODER", text=["Old Encoder 1.0"]))
    id3.add(mutagen.id3.TSSE(encoding=3, text=["Old Encoder 1.0"]))
    id3.add(mutagen.id3.TLEN(encoding=3, text=["1234"]))
    id3.add(COMM(encoding=3, lang="eng", desc="iTunSMPB", text=[" 00000000 00000840"]))
    id3.add(TXXX(encoding=3, desc="KEEPME", text=["kept"]))
    id3.save(str(source), v2_version=4)

    for target in ("opus", "flac", "aac", "mp3"):
        dest = _convert(source, target, tmp_path)
        found, _ = read_tags(dest)
        names = {k.lower() for k in found}
        assert found["KEEPME"] == ["kept"]
        assert not {"nom:mood-strict", "itunsmpb", "language", "encodersettings"} & names
        assert "Old Encoder 1.0" not in [v for values in found.values() for v in values]
        assert ("comment:itunsmpb" in names) == (target == "mp3")


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", list(_TARGETS))
def test_a_file_without_tags_and_a_file_with_odd_ones_convert(
    blank: dict[str, Path], tmp_path: Path, target: str
) -> None:
    bare = tmp_path / "bare.flac"
    shutil.copy(blank["flac"], bare)
    assert not read_tags(bare)[0]
    (tmp_path / "bare").mkdir()
    assert not [k for k in read_tags(_convert(bare, target, tmp_path / "bare"))[0] if k.upper() != "ENCODER"]

    odd = tmp_path / "odd.flac"
    shutil.copy(blank["flac"], odd)
    flac = FLAC(str(odd))
    flac["TITLE"] = [""]
    flac["GENRE"] = ["Rock\x00Pop"]
    flac["ARTIST"] = ["A", "A"]
    flac["COMMENT"] = ["x" * 100_000]
    flac.save()
    (tmp_path / "odd").mkdir()

    found, _ = read_tags(_convert(odd, target, tmp_path / "odd"))

    assert "TITLE" not in found
    assert found["GENRE"] == ["Rock", "Pop"]
    assert found["ARTIST"] == ["A", "A"]
    assert found["COMMENT"] == ["x" * 100_000]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_an_mp3_without_an_id3_header_converts(blank: dict[str, Path], tmp_path: Path) -> None:
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    ID3(str(source)).delete()
    with pytest.raises(ID3NoHeaderError):
        ID3(str(source))

    dest = _convert(source, "opus", tmp_path)

    assert not [k for k in read_tags(dest)[0] if k.upper() != "ENCODER"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", ["opus", "flac"])
def test_a_tag_name_vorbis_cannot_spell_is_kept_under_the_nearest_name(
    blank: dict[str, Path], tmp_path: Path, target: str
) -> None:
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    id3 = ID3()
    id3.add(TXXX(encoding=3, desc="Caf\u00e9=1", text=["v"]))
    id3.add(COMM(encoding=3, lang="deu", desc="\u6b4c", text=["w"]))
    id3.save(str(source), v2_version=4)

    tags: Any = mutagen.File(str(_convert(source, target, tmp_path))).tags

    assert tags["Cafe_1"] == ["v"]
    assert tags["COMMENT:_"] == ["w"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", ["opus", "flac"])
def test_a_txxx_frame_without_a_description_is_kept_under_the_name_txxx(
    blank: dict[str, Path], tmp_path: Path, target: str
) -> None:
    source = tmp_path / "s.mp3"
    shutil.copy(blank["mp3"], source)
    id3 = ID3()
    id3.add(TXXX(encoding=3, desc="", text=["nameless"]))
    id3.save(str(source), v2_version=4)

    tags: Any = mutagen.File(str(_convert(source, target, tmp_path))).tags

    assert tags["TXXX"] == ["nameless"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_NAMES)
def test_dates_as_itunes_and_older_vorbis_files_write_them_reach_the_date_of_an_mp3(
    blank: dict[str, Path], tmp_path: Path
) -> None:
    for fmt, name, value, date in (
        ("m4a", "\xa9day", "2010-02-03T08:00:00Z", "2010-02-03 08:00:00"),
        ("flac", "YEAR", "1983", "1983"),
        ("flac", "DATE", "Feb 2010", None),
    ):
        source = tmp_path / _FORMATS[fmt][0]
        shutil.copy(blank[fmt], source)
        audio: Any = mutagen.File(str(source))
        if audio.tags is None:
            audio.add_tags()
        audio.tags[name] = [value]
        audio.save()

        id3 = ID3(str(_convert(source, "mp3", tmp_path)))

        assert [str(f) for f in id3.getall("TDRC")] == ([date] if date else [])
        if date is None:
            assert id3["TXXX:DATE"].text == [value]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
def test_numbers_an_mp4_atom_cannot_hold_are_kept_as_text(blank: dict[str, Path], tmp_path: Path) -> None:
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    odd = {"BPM": ["fast", "nan", "90000"], "COMPILATION": ["maybe"], "TRACKNUMBER": ["A1"], "DISCTOTAL": ["2"]}
    flac = FLAC(str(source))
    flac.update(odd)
    flac.save()

    found, _ = read_tags(_convert(source, "aac", tmp_path))

    assert missing_tags(odd, found) == []


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves(_KEPT)
@pytest.mark.parametrize("target", list(_TARGETS))
@pytest.mark.parametrize("tags", [{"TRACKNUMBER": ["0"], "TRACKTOTAL": ["12"]}, {"TRACKNUMBER": ["00"]}])
def test_a_track_zero_stays_a_track_zero(
    blank: dict[str, Path], tmp_path: Path, tags: dict[str, list[str]], target: str
) -> None:
    # An MP4 number atom says 0 for "no number", so a hidden first track needs another place there.
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    flac = FLAC(str(source))
    flac.update(tags)
    flac.save()

    found, _ = read_tags(_convert(source, target, tmp_path))

    assert [int(n) for n in found["TRACKNUMBER"]] == [0]
    assert found.get("TRACKTOTAL") == tags.get("TRACKTOTAL")
    assert missing_tags(tags, {"TRACKTOTAL": ["12"]}) == ["TRACKNUMBER"]


@pytest.mark.spec("20261225-230643-conversion-keeps-the-cover-art-and-every-text-tag-of-the-source")
@pytest.mark.proves("A value without any text is not a value and is left out")
def test_an_empty_value_is_left_out_and_does_not_fail_the_conversion(blank: dict[str, Path], tmp_path: Path) -> None:
    source = tmp_path / "s.flac"
    shutil.copy(blank["flac"], source)
    flac = FLAC(str(source))
    flac.update({"MOOD": ["abc", ""], "GROUPING": [""]})
    flac.save()

    found, _ = read_tags(_convert(source, "opus", tmp_path))

    assert found["MOOD"] == ["abc"]
    assert "GROUPING" not in found
