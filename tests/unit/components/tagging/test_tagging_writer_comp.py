"""Tests for nomarr.components.tagging.tagging_writer_comp module."""

from __future__ import annotations

import errno
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import mutagen
import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from nomarr.components.tagging.safe_write_comp import (
    DURATION_TOLERANCE_S,
    _AudioProperties,
)
from nomarr.components.tagging.tag_write_plan_comp import filter_tags_for_mode
from nomarr.components.tagging.tagging_writer_comp import TagWriter, _MP3Writer, _MP4Writer, _VorbisWriter
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.helpers.tag_key_mapping import FileTagNames

_GOOD_PROPS = _AudioProperties(duration=180.0, sample_rate=44100, channels=2)

_FIXTURE_DIR = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"


def _valid_library_path(relative: str) -> LibraryPath:
    return LibraryPath(
        relative=relative,
        absolute=Path("/music") / relative,
        library_id=1,
        status="valid",
    )


def _make_tags() -> Tags:
    return Tags(items=(Tag(name="genre", values=("rock", "pop")),))


class TestTagWriterWrite:
    """Tests for ``TagWriter.write()``."""

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_write_raises_runtime_error_for_unsupported_extension(self) -> None:
        """An unrecognized extension is rejected at the public in-place entry point."""
        writer = TagWriter()
        lib_path = _valid_library_path("song.wav")

        with pytest.raises(RuntimeError, match="Unsupported file type"):
            writer.write(lib_path, _make_tags())

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_write_raises_value_error_for_invalid_path(self) -> None:
        writer = TagWriter()
        lib_path = LibraryPath(
            relative="song.mp3",
            absolute=Path("/music/song.mp3"),
            library_id=1,
            status="invalid_config",
            reason="missing on disk",
        )
        with pytest.raises(ValueError, match="invalid path"):
            writer.write(lib_path, _make_tags())


class TestTagWriterWriteSafe:
    """Tests for ``TagWriter.write_safe()``."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_write_safe_returns_failure_for_invalid_path(self) -> None:
        """A known library with a structurally invalid path returns the invalid_path fact."""
        writer = TagWriter()
        lib_path = LibraryPath(
            relative="song.mp3",
            absolute=Path("/music/song.mp3"),
            library_id=1,
            status="invalid_config",
            reason="missing on disk",
        )
        result = writer.write_safe(
            lib_path, _make_tags(), library_root=Path("/music"), expected_mtime_ms=1000, expected_size=0
        )
        assert result.success is False
        assert result.outcome is None
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "invalid_path"

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_write_safe_invalid_path_without_library_reports_library_unresolved(self) -> None:
        """An invalid path with no owning library is the non-retryable domain-miss outcome."""
        writer = TagWriter()
        lib_path = LibraryPath(
            relative="song.mp3",
            absolute=Path("/music/song.mp3"),
            library_id=None,
            status="invalid_config",
            reason="missing on disk",
        )
        result = writer.write_safe(
            lib_path, _make_tags(), library_root=Path("/music"), expected_mtime_ms=1000, expected_size=0
        )
        assert result.success is False
        assert result.outcome == "library_unresolved"
        assert result.fs_fact is None


class TestWriteSafeRealCallerPath:
    """Non-mock caller path: real TagWriter.write_safe -> safe_write_tags -> _write_to_path -> _MP3Writer."""

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    def test_real_callers_write_and_reopen(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative="song.mp3", absolute=original, library_id=1, status="valid")
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            lambda _p: _GOOD_PROPS,
        )
        # The capability boundary is substituted with True so the temp keeps its audio
        # extension (the hardlink temp is ``{uuid}_song.mp3``); the fallback temp is
        # ``*.nomarr-tmp`` and would not round-trip through ``_write_to_path``'s extension
        # routing, which is what the unit fallback tests (byte-writer ``write_fn``) pin.
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: True,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)
        writer = TagWriter()

        result = writer.write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        id3 = ID3(str(original))
        assert any(getattr(frame, "desc", "") == "nom:genre" for frame in id3.values())

    @pytest.mark.spec("20261222-023510-an-oserror-is-classified-by-errno-alone")
    @pytest.mark.proves("errors are classified by errno alone")
    @pytest.mark.integration
    def test_real_callers_classify_replace_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative="song.mp3", absolute=original, library_id=1, status="valid")
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            lambda _p: _GOOD_PROPS,
        )
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: True,
        )

        def boom_replace(*_a: object, **_k: object) -> None:
            raise OSError(errno.EACCES, "replace denied")

        monkeypatch.setattr("nomarr.components.tagging.safe_write_comp.os.replace", boom_replace)
        mtime_ms = int(original.stat().st_mtime * 1000)
        writer = TagWriter()

        result = writer.write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is False
        assert result.fs_fact is not None
        assert result.fs_fact.kind == "permission_denied"
        assert original.read_bytes() == b"headerless audio bytes"

    @pytest.mark.spec("20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner")
    @pytest.mark.proves("use names the scanner does not ingest")
    @pytest.mark.integration
    def test_real_callers_fallback_writes_through_nomarr_tmp(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """C2: the real fallback branch writes through the non-audio ``.nomarr-tmp`` temp.

        Only the probe and filesystem-capability boundaries are substituted; the real
        ``TagWriter.write_safe`` -> ``safe_write_tags`` -> ``_write_to_path`` -> ``_MP3Writer``
        closure runs on a real file. The format must come from the original path (the
        ``source_ext`` hint), never from the ``.nomarr-tmp`` temp name.
        """
        original = tmp_path / "song.mp3"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative="song.mp3", absolute=original, library_id=1, status="valid")
        probed: list[Path] = []

        def recording_probe(path: Path) -> _AudioProperties:
            probed.append(Path(path))
            return _GOOD_PROPS

        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            recording_probe,
        )
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: False,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)
        writer = TagWriter()

        result = writer.write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        # The second probe target is the fallback's same-directory temp: non-audio, yet written.
        assert len(probed) == 2
        temp_path = probed[1]
        assert temp_path.name.endswith(".nomarr-tmp")
        assert not temp_path.exists()
        assert list(tmp_path.glob(".*.nomarr-tmp")) == []
        id3 = ID3(str(original))
        assert any(getattr(frame, "desc", "") == "nom:genre" for frame in id3.values())

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.integration
    def test_real_callers_contain_unsupported_extension(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A ``.wav`` original has no writer: the real ``write_safe`` refuses it and leaves the file alone."""
        original = tmp_path / "song.wav"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative="song.wav", absolute=original, library_id=1, status="valid")
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            lambda _p: _GOOD_PROPS,
        )
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: False,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)
        writer = TagWriter()

        result = writer.write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is False
        assert result.outcome == "probe_unsupported"
        assert original.read_bytes() == b"headerless audio bytes"
        assert list(tmp_path.glob(".*.nomarr-tmp")) == []

    @pytest.mark.spec("20261221-061056-audio-tag-writes-preserve-audio-content-and-replace-files-safely")
    @pytest.mark.proves("The copy is probed for duration within one second, sample rate and channel count")
    @pytest.mark.integration
    def test_real_probe_and_sanity_check_on_real_audio(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """C4: the real ``_probe_audio_properties`` body runs over a real FLAC fixture.

        Every other real-caller test stubs the probe. Only the filesystem-capability boundary
        (``_supports_hardlinks``) is substituted here; the probe, ``_check_audio_properties``,
        the real ``_VorbisWriter`` and ``safe_write_tags`` all run over real audio.
        """
        fixture = (
            Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack/cooltrack.flac"
        )
        original = tmp_path / "cooltrack.flac"
        shutil.copy2(fixture, original)
        lib_path = LibraryPath(relative="cooltrack.flac", absolute=original, library_id=1, status="valid")

        before_file = mutagen.File(str(original))
        assert before_file is not None
        before = before_file.info

        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: True,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)

        result = TagWriter().write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        after_file = mutagen.File(str(original))
        assert after_file is not None
        after = after_file.info
        assert abs(after.length - before.length) <= DURATION_TOLERANCE_S
        assert after.sample_rate == before.sample_rate
        assert after.channels == before.channels
        assert list(tmp_path.glob(".*.nomarr-tmp")) == []
        assert list(tmp_path.glob(".*.nomarr-bak")) == []

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    @pytest.mark.requires_audio
    def test_real_callers_round_trip_opus_with_real_probe(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Opus works end to end through the real probe and real ``OggOpus`` writer (no stub)."""
        original = tmp_path / "cooltrack.opus"
        shutil.copy2(_FIXTURE_DIR / "cooltrack.opus", original)
        lib_path = LibraryPath(relative=original.name, absolute=original, library_id=1, status="valid")
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: True,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)

        result = TagWriter().write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        tags = OggOpus(str(original)).tags
        assert tags is not None
        assert tags["NOM_GENRE"] == ["rock", "pop"]

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    @pytest.mark.requires_audio
    def test_an_opus_stream_in_an_ogg_file_is_tagged(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The reader and the safe-write probe follow the stream, so the writer does too."""
        original = tmp_path / "cooltrack.ogg"
        shutil.copy2(_FIXTURE_DIR / "cooltrack.opus", original)
        lib_path = LibraryPath(relative=original.name, absolute=original, library_id=1, status="valid")
        monkeypatch.setattr("nomarr.components.tagging.safe_write_comp._supports_hardlinks", lambda *_a, **_k: True)

        result = TagWriter().write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=int(original.stat().st_mtime * 1000),
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        tags = OggOpus(str(original)).tags
        assert tags is not None
        assert tags["NOM_GENRE"] == ["rock", "pop"]

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.integration
    def test_real_callers_contain_writer_failure_with_fake_container(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A writer that raises is contained into ``success=False`` and leaves the original intact."""
        original = tmp_path / "song.flac"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative=original.name, absolute=original, library_id=1, status="valid")
        container = MagicMock()
        container.tags = None
        container.add_tags.side_effect = None
        monkeypatch.setattr("nomarr.components.tagging.tagging_writer_comp.FLAC", MagicMock(return_value=container))
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._probe_audio_properties",
            lambda _p: _GOOD_PROPS,
        )
        monkeypatch.setattr(
            "nomarr.components.tagging.safe_write_comp._supports_hardlinks",
            lambda *_a, **_k: True,
        )
        mtime_ms = int(original.stat().st_mtime * 1000)

        result = TagWriter().write_safe(
            lib_path,
            _make_tags(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is False
        assert result.outcome == "write_failed"
        assert original.read_bytes() == b"headerless audio bytes"


class TestWriterRealRoundTripPerContainer:
    """Site 1: each real format writer persists ``nom:`` tags read back from disk."""

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    @pytest.mark.requires_audio
    def test_mp4_writer_round_trip_persists_nom_atom(self, tmp_path: Path) -> None:
        """``_MP4Writer.write`` reaches ``save()`` and the freeform atom is on disk."""
        target = tmp_path / "cooltrack.m4a"
        shutil.copy2(_FIXTURE_DIR / "cooltrack.m4a", target)

        _MP4Writer().write(target, {"genre": ["rock"]})

        tags = MP4(str(target)).tags
        assert tags is not None
        atom_key = "----:com.apple.iTunes:nom:genre"
        assert atom_key in tags
        assert bytes(tags[atom_key][0]) == b"rock"

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    @pytest.mark.requires_audio
    @pytest.mark.parametrize(
        ("source_ext", "constructor"),
        [("flac", FLAC), ("ogg", OggVorbis), ("opus", OggOpus)],
    )
    def test_vorbis_writer_round_trip_persists_nom_comment(
        self,
        tmp_path: Path,
        source_ext: str,
        constructor: type[mutagen.FileType],
    ) -> None:
        """``_VorbisWriter.write`` reaches ``save()`` for flac/ogg/opus.

        mutagen lower-cases Vorbis keys on write and ``VCommentDict`` lookups are
        case-insensitive, so ``["NOM_GENRE"]`` finds the on-disk ``nom_genre``.
        """
        target = tmp_path / f"cooltrack.{source_ext}"
        shutil.copy2(_FIXTURE_DIR / f"cooltrack.{source_ext}", target)

        _VorbisWriter().write(target, {"genre": ["rock"]}, source_ext=source_ext)

        tags = constructor(str(target)).tags
        assert tags is not None
        assert tags["NOM_GENRE"] == ["rock"]

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves(
        "MP3 uses ID3 text frames, MP4 freeform atoms, and FLAC, OGG and Opus Vorbis comments, so other programs can read them."
    )
    @pytest.mark.integration
    def test_mp3_writer_round_trip_persists_nom_frame(self, tmp_path: Path) -> None:
        """``_MP3Writer.write`` works on a synthetic headerless file (only MP3 worked pre-fix)."""
        target = tmp_path / "song.mp3"
        target.write_bytes(b"headerless audio bytes")

        _MP3Writer().write(target, {"genre": ["rock"]})

        id3 = ID3(str(target))
        assert any(
            getattr(frame, "desc", "") == "nom:genre" and getattr(frame, "text", []) == ["rock"]
            for frame in id3.values()
        )

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves("Nomarr's tags use each format's native way to hold several values")
    @pytest.mark.integration
    def test_mp3_writer_round_trip_persists_native_multi_value_frame(self, tmp_path: Path) -> None:
        """Site 4: a production tuple payload persists as one native ID3v2.4 multi-value frame.

        ``TagWriter.write_safe`` always hands the writer a tuple payload (``Tags.to_dict()``);
        the multi-value branch must therefore accept tuples and store a native list on disk
        (``["rock", "pop"]``), never one ``_to_text_value`` JSON string (``'["rock","pop"]'``).
        """
        target = tmp_path / "song.mp3"
        target.write_bytes(b"headerless audio bytes")

        _MP3Writer().write(target, {"genre": ("rock", "pop")})

        frame = next(f for f in ID3(str(target)).values() if getattr(f, "desc", "") == "nom:genre")
        assert frame.text == ["rock", "pop"]
        assert frame.text != ['["rock","pop"]']

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves("A value that is not a list of texts is written as one JSON text")
    @pytest.mark.integration
    @pytest.mark.parametrize(
        ("payload", "expected_frame_text"),
        [
            ((1, 2), ["[1,2]"]),
            (("rock", 1), ['["rock",1]']),
            ("rock", ["rock"]),
        ],
        ids=["int-tuple-keeps-json", "mixed-tuple-keeps-json", "scalar-keeps-text"],
    )
    def test_mp3_writer_keeps_json_branch_for_non_str_tuple_elements(
        self,
        tmp_path: Path,
        payload: object,
        expected_frame_text: list[str],
    ) -> None:
        """A non-``str``-element payload keeps the ``_to_text_value`` branch, not native multi-value.

        Discrimination: the native branch is gated by
        ``all(isinstance(x, str) for x in tag_value)``. Dropping that gate while keeping the
        widening/normalization would persist ``(1, 2)`` natively as ``["1", "2"]`` and
        ``("rock", 1)`` as ``["rock", "1"]``; the scalar ``"rock"`` must stay ``["rock"]``.
        The assertions pin the on-disk frame text read back from a real file.
        """
        target = tmp_path / "song.mp3"
        target.write_bytes(b"headerless audio bytes")

        _MP3Writer().write(target, {"genre": payload})

        frame = next(f for f in ID3(str(target)).values() if getattr(f, "desc", "") == "nom:genre")
        assert frame.text == expected_frame_text

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves("A value that is not a list of texts is written as one JSON text")
    @pytest.mark.integration
    @pytest.mark.requires_audio
    def test_mp4_writer_keeps_json_branch_for_non_str_tuple_elements(self, tmp_path: Path) -> None:
        """A non-``str``-element payload on MP4 keeps one ``_to_text_value`` JSON atom value.

        Discrimination: dropping the ``all(isinstance(x, str))`` gate while keeping the
        ``list | tuple`` widening would persist ``(1, 2)`` as two freeform values
        ``[b"1", b"2"]``; the corrected writer must instead encode ``_to_text_value((1, 2))``
        as a single ``[b"[1,2]"]`` read back from the real fixture on disk.
        """
        target = tmp_path / "cooltrack.m4a"
        shutil.copy2(_FIXTURE_DIR / "cooltrack.m4a", target)

        _MP4Writer().write(target, {"genre": (1, 2)})

        tags = MP4(str(target)).tags
        assert tags is not None
        values = [bytes(value) for value in tags["----:com.apple.iTunes:nom:genre"]]
        assert values == [b"[1,2]"]
        assert values != [b"1", b"2"]

    @pytest.mark.spec("20261221-061018-nomarr-writes-namespaced-tags-in-the-native-format-of-each-audio-contain")
    @pytest.mark.proves("A value that is not a list of texts is written as one JSON text")
    @pytest.mark.integration
    @pytest.mark.requires_audio
    @pytest.mark.parametrize(
        ("source_ext", "constructor"),
        [("flac", FLAC), ("ogg", OggVorbis)],
    )
    def test_vorbis_writer_keeps_json_branch_for_non_str_tuple_elements(
        self,
        tmp_path: Path,
        source_ext: str,
        constructor: type[mutagen.FileType],
    ) -> None:
        """A non-``str``-element payload on Vorbis keeps one JSON comment value.

        Discrimination: dropping the ``all(isinstance(x, str))`` gate while keeping the
        ``list | tuple`` widening would persist ``(1, 2)`` natively as ``["1", "2"]``;
        the corrected writer must instead store ``_to_text_value((1, 2))`` as
        ``["[1,2]"]`` read back from the real fixture on disk.
        """
        target = tmp_path / f"cooltrack.{source_ext}"
        shutil.copy2(_FIXTURE_DIR / f"cooltrack.{source_ext}", target)

        _VorbisWriter().write(target, {"genre": (1, 2)}, source_ext=source_ext)

        tags = constructor(str(target)).tags
        assert tags is not None
        assert tags["NOM_GENRE"] == ["[1,2]"]
        assert tags["NOM_GENRE"] != ["1", "2"]


class TestFileTagNamesRealWrite:
    """A song's versioned database tag lands in the file as ``nom:{label}`` (real write, real fixtures)."""

    _LONG = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
    _LONG_VORBIS = "NOM_HAPPY_MUSICNN_MOOD_HAPPY_MSD_MUSICNN_1"

    @staticmethod
    def _plan() -> Tags:
        assignments = [
            SongTagAssignment(name="nom:happy_musicnn_mood_happy-msd-musicnn-1", value="0.83", namespace="nom"),
            SongTagAssignment(name="nom:mood-strict", value="happy", namespace="nom"),
        ]
        planned = filter_tags_for_mode(assignments, FileTagNames(), "full")
        assert planned is not None
        return planned

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.proves("the file writer maps it to the label alone")
    @pytest.mark.integration
    @pytest.mark.requires_audio
    @pytest.mark.parametrize(
        ("source_ext", "constructor"),
        [("m4a", MP4), ("flac", FLAC), ("ogg", OggVorbis)],
    )
    def test_score_lands_under_its_label_old_long_names_are_replaced_and_a_rewrite_is_a_no_op(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        source_ext: str,
        constructor: type[mutagen.FileType],
    ) -> None:
        original = tmp_path / f"cooltrack.{source_ext}"
        shutil.copy2(_FIXTURE_DIR / f"cooltrack.{source_ext}", original)
        lib_path = LibraryPath(relative=original.name, absolute=original, library_id=1, status="valid")
        monkeypatch.setattr("nomarr.components.tagging.safe_write_comp._supports_hardlinks", lambda *_a, **_k: True)
        # An earlier write left the score under its long versioned name.
        TagWriter().write(lib_path, Tags(items=(Tag(name=self._LONG, values=("0.5",)),)))

        def write_again() -> dict[str, list[str]]:
            mtime_ms = int(original.stat().st_mtime * 1000)
            result = TagWriter().write_safe(
                lib_path,
                self._plan(),
                library_root=tmp_path,
                expected_mtime_ms=mtime_ms,
                expected_size=original.stat().st_size,
            )
            assert result.success is True
            tags = constructor(str(original)).tags
            assert tags is not None
            keys = list(tags.keys())
            if source_ext == "m4a":
                return {
                    key: [bytes(v).decode() for v in tags[key]]
                    for key in keys
                    if key.startswith("----:com.apple.iTunes:nom")
                }
            return {key: list(tags[key]) for key in keys if key.upper().startswith("NOM_")}

        first = write_again()
        if source_ext == "m4a":
            assert first == {
                "----:com.apple.iTunes:nom:happy": ["0.83"],
                "----:com.apple.iTunes:nom:mood-strict": ["happy"],
            }
        else:
            assert {key.upper(): value for key, value in first.items()} == {
                "NOM_HAPPY": ["0.83"],
                "NOM_MOOD_STRICT": ["happy"],
            }
        assert write_again() == first

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.proves("A head's score is written to files as nom:{label}")
    @pytest.mark.unit
    def test_mp3_score_lands_as_txxx_nom_label(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        original = tmp_path / "song.mp3"
        original.write_bytes(b"headerless audio bytes")
        lib_path = LibraryPath(relative="song.mp3", absolute=original, library_id=1, status="valid")
        monkeypatch.setattr("nomarr.components.tagging.safe_write_comp._probe_audio_properties", lambda _p: _GOOD_PROPS)
        monkeypatch.setattr("nomarr.components.tagging.safe_write_comp._supports_hardlinks", lambda *_a, **_k: True)
        TagWriter().write(lib_path, Tags(items=(Tag(name=self._LONG, values=("0.5",)),)))
        mtime_ms = int(original.stat().st_mtime * 1000)

        result = TagWriter().write_safe(
            lib_path,
            self._plan(),
            library_root=tmp_path,
            expected_mtime_ms=mtime_ms,
            expected_size=original.stat().st_size,
        )

        assert result.success is True
        written = {str(f.desc): list(f.text) for f in ID3(str(original)).values() if hasattr(f, "desc")}
        assert written == {"nom:happy": ["0.83"], "nom:mood-strict": ["happy"]}


class TestWriteSafeUnwritableFormat:
    """A scanned format Nomarr cannot write is refused before any copy of the file is made."""

    @pytest.mark.spec("20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original")
    @pytest.mark.proves("A failed or refused tag write leaves the original file intact and reports the failure")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_wav_is_refused_without_copying_the_file(self, tmp_path: Path) -> None:
        wav = tmp_path / "song.wav"
        wav.write_bytes(b"RIFF")
        with patch("nomarr.components.tagging.tagging_writer_comp.safe_write_tags") as safe_write:
            result = TagWriter().write_safe(_valid_library_path(str(wav)), _make_tags(), tmp_path, 0, 0)

        assert result.success is False
        assert result.outcome == "probe_unsupported"
        safe_write.assert_not_called()
