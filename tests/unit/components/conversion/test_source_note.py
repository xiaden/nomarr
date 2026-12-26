"""A source record is one line of text, and the same line is the conversion note in the file.

Proves the text round-trips through ``source_label`` and ``parse_source_label`` for every shape the
label can take, that a note which is not a label is ignored and never an error, that a file's note is
read in every tag container, and that a song gets a note in its file only when it was converted or
dismissed.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from mutagen.id3 import TXXX
from mutagen.mp4 import MP4FreeForm

from nomarr.components.conversion.conversion_note_comp import read_conversion_note
from nomarr.components.conversion.conversion_record_comp import note_for_file
from nomarr.components.conversion.format_policy_comp import (
    FormatPolicy,
    SourceAudio,
    parse_source_label,
    reacquire_reason,
    reacquire_reason_of_label,
    source_label,
    visible_label,
)
from nomarr.helpers.constants.format_conversion import DISMISSED_SUFFIX, NO_BETTER_COPY_SUFFIX
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

_SPEC_TAKES_RECORD = "20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file"
_SPEC_CONVERTED_NOTE = "20261226-024250-a-converted-file-carries-a-note-of-what-it-was-made-from"
_SPEC_DISMISSED_STAYS = "20261226-024246-a-dismissed-song-stays-off-the-re-acquire-list-after-the-library-is-clea"

_SPEC_LEAVES = "20261226-060350-a-song-leaves-the-re-acquire-list-when-lidarr-s-lossless-copy-is-no-bett"
_SPEC_SWITCH = "20261226-060350-leaving-out-songs-with-no-better-copy-can-be-switched-off"
_SPEC_MARKED = "20261226-060352-a-song-with-no-better-copy-is-marked-so-in-its-source-record-and-its-not"

_SHAPES = [
    SourceAudio("mp3", 128, 44100, 2),
    SourceAudio("aac", 256, 48000, 2),
    SourceAudio("flac", None, 44100, 2, bits_per_sample=16),
    SourceAudio("flac", None, 96000, 2, bits_per_sample=24),
    SourceAudio("pcm_s16le", None, 22050, 2, bits_per_sample=16),
    SourceAudio("vorbis", 192, 44100, 6),
    SourceAudio("flac", None, 48000, 8, bits_per_sample=24),
    SourceAudio("mp3", None, 44100, 2),
    SourceAudio("opus", 160, None, 2),
    SourceAudio("alac", None, None, None),
]


@pytest.mark.spec(_SPEC_TAKES_RECORD)
@pytest.mark.proves("the scan reads nom:conversionnote")
@pytest.mark.unit
@pytest.mark.parametrize("source", _SHAPES)
@pytest.mark.parametrize("cutoff_hz", [None, 16000, 17400])
def test_every_label_the_converter_can_make_is_read_back(source: SourceAudio, cutoff_hz: int | None) -> None:
    label = source_label(source, cutoff_hz)

    parsed = parse_source_label(label)

    assert parsed is not None
    assert parsed.dismissed is False
    assert parsed.cutoff_hz == cutoff_hz
    assert (parsed.source.family, parsed.source.bitrate_kbps, parsed.source.sample_rate) == (
        source.family,
        source.bitrate_kbps if not source.lossless else None,
        source.sample_rate,
    )
    assert parsed.source.channels == (source.channels if (source.channels or 0) > 2 else None)
    assert source_label(parsed.source, parsed.cutoff_hz) == label
    # The verdict from the text is the verdict from the audio the text describes.
    assert reacquire_reason_of_label(label, FormatPolicy()) == reacquire_reason(
        parsed.source, parsed.cutoff_hz, FormatPolicy()
    )


@pytest.mark.spec(_SPEC_TAKES_RECORD)
@pytest.mark.proves("the scan reads nom:conversionnote")
@pytest.mark.unit
@pytest.mark.parametrize(
    "text",
    [
        "",
        "   ",
        "hello world",
        "mp3 128",
        "mp3 128k, lowpass",
        "mp3 128k, 2ch, 2ch",
        "mp3 128k; dismissed; dismissed",
        "MP3 128k",
    ],
)
def test_a_note_that_is_not_a_label_is_ignored(text: str) -> None:
    assert parse_source_label(text) is None
    assert reacquire_reason_of_label(text, FormatPolicy()) is None


@pytest.mark.spec(_SPEC_TAKES_RECORD)
@pytest.mark.proves("the scan reads nom:conversionnote")
@pytest.mark.unit
def test_a_note_is_read_from_each_tag_container_and_a_bad_one_is_no_note() -> None:
    label = "mp3 128k 44.1kHz, lowpass 16.0kHz"

    id3 = {"TXXX:nom:conversionnote": TXXX(encoding=3, desc="nom:conversionnote", text=[label])}
    mp4 = {"----:com.apple.iTunes:nom:conversionnote": [MP4FreeForm(label.encode())]}
    vorbis = {"NOM_CONVERSIONNOTE": [label]}
    vorbis_lower = {"nom_conversionnote": [label]}

    assert [read_conversion_note(tags) for tags in (id3, mp4, vorbis, vorbis_lower)] == [label] * 4
    assert read_conversion_note({"NOM_HAPPY": ["0.5"]}) is None
    assert read_conversion_note({"NOM_CONVERSIONNOTE": ["not a label"]}) is None
    assert read_conversion_note(None) is None


@pytest.mark.spec(_SPEC_DISMISSED_STAYS)
@pytest.mark.proves("Scanning and analysing the same file again does not put it back on the list.")
@pytest.mark.unit
def test_a_dismissed_label_has_no_reason_whatever_the_bars_say_and_shows_without_the_mark() -> None:
    label = "mp3 96k 44.1kHz, lowpass 15.0kHz"
    dismissed = label + DISMISSED_SUFFIX

    assert reacquire_reason_of_label(label, FormatPolicy()) is not None
    assert reacquire_reason_of_label(dismissed, FormatPolicy()) is None
    assert reacquire_reason_of_label(dismissed, FormatPolicy(reacquire_kbps={"mp3": 999})) is None
    assert visible_label(dismissed) == label
    parsed = parse_source_label(dismissed)
    assert parsed is not None
    assert parsed.dismissed is True
    assert (parsed.source.family, parsed.source.bitrate_kbps, parsed.cutoff_hz) == ("mp3", 96, 15000)


def _db(record: tuple[str | None, str | None] | None) -> MagicMock:
    db = MagicMock()
    db.library.get_conversion.return_value = record
    return db


def _song(path: str) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=path)


@pytest.mark.spec(_SPEC_CONVERTED_NOTE)
@pytest.mark.proves("The conversion writes the source's description into the new file as nom:conversionnote.")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("record", "path", "size", "expected"),
    [
        # converted: the file's codec is no longer the recorded one
        (("mp3 128k 44.1kHz", "mp3 under 224k"), "a/b.opus", 1_000_000, "mp3 128k 44.1kHz"),
        (("flac 16-bit 44.1kHz", None), "a/b.opus", 1_000_000, "flac 16-bit 44.1kHz"),
        (("alac 16-bit 44.1kHz", None), "a/b.m4a", 1_000_000, "alac 16-bit 44.1kHz"),  # ALAC made AAC, same extension
        # never converted: the file can be measured again, so no note
        (("mp3 128k 44.1kHz", "mp3 under 224k"), "a/b.mp3", 4_000_000, None),
        (("alac 16-bit 44.1kHz", None), "a/b.m4a", 40_000_000, None),
        (None, "a/b.mp3", 4_000_000, None),
        ((None, None), "a/b.mp3", 4_000_000, None),
        # dismissed: always, converted or not
        (("mp3 128k 44.1kHz; dismissed", None), "a/b.mp3", 4_000_000, "mp3 128k 44.1kHz; dismissed"),
        (("mp3 128k 44.1kHz; dismissed", None), "a/b.opus", 1_000_000, "mp3 128k 44.1kHz; dismissed"),
    ],
)
def test_a_song_has_a_note_only_when_it_was_converted_or_dismissed(
    record: tuple[str | None, str | None] | None, path: str, size: int, expected: str | None
) -> None:
    note, recorded = note_for_file(_db(record), _song(path), file_size=size, duration_seconds=240.0)

    assert note == expected
    assert recorded is (record is not None and record[0] is not None)


_SAME_TRACK = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"


def _alac(path: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono",
            "-t",
            "2",
            "-c:a",
            "alac",
            str(path),
        ],
        check=True,
    )


@pytest.mark.spec(_SPEC_CONVERTED_NOTE)
@pytest.mark.proves("The conversion writes the source's description into the new file as nom:conversionnote.")
@pytest.mark.unit
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI")
@pytest.mark.parametrize(
    ("record", "kind", "expected"),
    [
        # the extension leaves the codec open: the header says what the file is now
        ("opus 96k 48kHz", "opus-in-ogg", None),  # never converted
        ("vorbis 192k 44.1kHz", "opus-in-ogg", "vorbis 192k 44.1kHz"),  # Vorbis made Opus, same extension
        ("alac 16-bit 44.1kHz", "quiet-alac", None),  # never converted, though far below 500 kbps
        ("alac 16-bit 44.1kHz", "aac", "alac 16-bit 44.1kHz"),
        ("aac 128k 44.1kHz", "aac", None),
    ],
)
def test_the_codec_of_an_open_extension_is_read_from_the_file(
    tmp_path: Path, record: str, kind: str, expected: str | None
) -> None:
    path = tmp_path / ("a.ogg" if kind == "opus-in-ogg" else "a.m4a")
    if kind == "opus-in-ogg":
        shutil.copy2(_SAME_TRACK / "cooltrack.opus", path)
    elif kind == "aac":
        shutil.copy2(_SAME_TRACK / "cooltrack.m4a", path)
    else:
        _alac(path)

    note, _ = note_for_file(
        _db((record, None)), _song(path.name), file_size=path.stat().st_size, duration_seconds=2.0, path=path
    )

    assert note == expected


_FELL_SHORT = "flac 16-bit 22.05kHz"  # sampled under 38 kHz: short of the default cutoff bar


@pytest.mark.spec(_SPEC_LEAVES)
@pytest.mark.proves("The song is left out of the list without anyone dismissing it.")
@pytest.mark.unit
def test_a_marked_label_has_no_reason_while_the_switch_is_on_and_its_old_one_when_off() -> None:
    marked = _FELL_SHORT + NO_BETTER_COPY_SUFFIX
    both = marked + DISMISSED_SUFFIX

    assert reacquire_reason_of_label(_FELL_SHORT, FormatPolicy()) is not None
    assert reacquire_reason_of_label(marked, FormatPolicy()) is None
    assert reacquire_reason_of_label(marked, FormatPolicy(leave_out_no_better=False)) == reacquire_reason_of_label(
        _FELL_SHORT, FormatPolicy()
    )
    assert reacquire_reason_of_label(both, FormatPolicy(leave_out_no_better=False)) is None  # dismissed wins
    assert [visible_label(text) for text in (marked, both)] == [_FELL_SHORT] * 2
    for text, flags in ((_FELL_SHORT, (False, False)), (marked, (True, False)), (both, (True, True))):
        parsed = parse_source_label(text)
        assert parsed is not None
        assert (parsed.no_better, parsed.dismissed) == flags
    assert parse_source_label(_FELL_SHORT + DISMISSED_SUFFIX + NO_BETTER_COPY_SUFFIX) is None  # not the written order


@pytest.mark.spec(_SPEC_SWITCH)
@pytest.mark.proves("With the switch off, every song left out this way is on the list again at once.")
@pytest.mark.unit
def test_the_switch_is_read_from_the_settings_and_defaults_to_on() -> None:
    from nomarr.components.conversion.format_settings_comp import policy_from_settings

    assert policy_from_settings(lambda _key, default: default).leave_out_no_better is True
    assert (
        policy_from_settings(
            lambda key, default: False if key == "format_reacquire_leave_out_no_better" else default
        ).leave_out_no_better
        is False
    )


@pytest.mark.spec(_SPEC_MARKED)
@pytest.mark.proves(
    "The mark follows the source's description, as the dismissed mark does, so clearing the library does not lose it."
)
@pytest.mark.unit
@pytest.mark.parametrize("path", ["a/b.flac", "a/b.opus"])
@pytest.mark.parametrize("suffix", [NO_BETTER_COPY_SUFFIX, NO_BETTER_COPY_SUFFIX + DISMISSED_SUFFIX])
def test_a_marked_song_has_its_note_converted_or_not(path: str, suffix: str) -> None:
    label = _FELL_SHORT + suffix

    note, recorded = note_for_file(_db((label, None)), _song(path), file_size=4_000_000, duration_seconds=240.0)

    assert (note, recorded) == (label, True)
