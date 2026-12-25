"""Transcode one audio file into a temp file, carry its tags and cover art across, then check it.

Encoding goes straight from the source: ffmpeg decodes to float and hands that
to the encoder, so there is never a lossless intermediate and no 16-bit
clipping of lossy decoder overshoots. Only the first audio stream is encoded;
standard tags come across with ``-map_metadata`` and cover art is copied with
mutagen, because ffmpeg cannot write pictures into every container.

The caller can hand in a function that finishes the file (writes the song's own tags). The one
full check (codec, length, decode end to end) runs last, on the finished file, so a tag or
cover write that breaks the container is caught too; then the file is synced to disk.
The temp file is left for the caller to move into place. ``nom:`` tags copied
from the source are scrubbed from it: the database holds the song's current
ones, and the converter writes those into the temp file next. So are the old container's own
fields that ``-map_metadata`` copies as if they were tags (``major_brand``,
``iTunSMPB``…): they describe the source file's container and encoding, and
are wrong for the new one. In Opus and FLAC files, MusicBrainz tags get the names
Vorbis comments use, because other programs do not look for the MP4 or ID3 ones.
"""

from __future__ import annotations

import base64
import contextlib
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus

from nomarr.components.conversion.audio_probe_comp import ProbeError, probe_audio
from nomarr.components.conversion.container_tags_comp import is_container_tag, rename_foreign_names

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from pathlib import Path

    from nomarr.components.conversion.format_policy_comp import FormatPolicy, SourceAudio

logger = logging.getLogger(__name__)

_DURATION_TOLERANCE_S = 1.0
# ffmpeg's muxer note when two packets share a timestamp. It is about container timestamps, not
# decoded audio: a source with a broken tail of one-sample packets (seen in an iTunes-style AAC)
# carries them into the new file, which still decodes in full and at the original's length.
_TIMESTAMP_ONLY = "non monotonically increasing dts"
_DECODED_US = re.compile(r"^out_time_us=(\d+)$", re.MULTILINE)  # ffmpeg's progress report
_NOM_PREFIXES = ("nom:", "nom_")
# Opus gains are relative to -23 LUFS (RFC 7845); ReplayGain 2 to -18 LUFS.
_R128_OFFSET_DB = -5.0


_UNREADABLE = "the converted file could not be read back"
_COVER_ART = "the original's cover art could not be read"


class TranscodeError(RuntimeError):
    """The file could not be converted; the original is untouched.

    ``str(error)`` is the detail for the log and may hold paths or ffmpeg's output;
    ``reason`` is the fixed sentence a client may read.
    """

    def __init__(self, detail: str, reason: str = "the file could not be converted; see the Nomarr log") -> None:
        super().__init__(detail)
        self.reason = reason


@dataclass(frozen=True)
class _Picture:
    data: bytes
    mime: str
    type: int
    desc: str


def transcode(
    source: Path,
    dest: Path,
    audio: SourceAudio,
    policy: FormatPolicy,
    *,
    soxr: bool,
    finish: Callable[[Path], None] | None = None,
) -> SourceAudio:
    """Encode *source* into *dest* per *policy*, copy its art, finish and verify it; return the new file's audio.

    Steps: encode, copy tags and art from the source, call *finish* with *dest* (the caller's
    own tag write), then check the finished file with one full decode and sync it to disk.
    *dest* is overwritten. On any failure it is removed and ``TranscodeError`` raised
    (an error raised by *finish* passes through after the removal).
    """
    target = policy.target_format
    try:
        _encode(source, dest, audio, policy, soxr=soxr)
        try:
            _retag(dest, source, target.codec)
        except TranscodeError:
            raise
        except Exception as exc:  # mutagen raises many types on a file the encoder left unreadable
            raise TranscodeError(f"converted file is unreadable: {exc}", _UNREADABLE) from exc
        if finish is not None:
            finish(dest)
        converted = _verify(dest, target.codec, audio.duration_seconds)
        with open(dest, "rb") as handle:
            os.fsync(handle.fileno())
    except Exception:
        with contextlib.suppress(OSError):
            dest.unlink()
        raise
    return converted


def _encode(source: Path, dest: Path, audio: SourceAudio, policy: FormatPolicy, *, soxr: bool) -> None:
    target = policy.target_format
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-map", "0:a:0"]
    # Ogg keeps its comments on the stream, every other container globally.
    cmd += ["-map_metadata", "0:s:a:0" if audio.family in ("vorbis", "opus") else "0"]
    if policy.downmix_stereo and audio.channels and audio.channels > 2:
        cmd += ["-ac", "2"]
    rate = audio.sample_rate
    if target.codec == "opus":
        rate = 48000  # Opus always runs at 48 kHz
    elif target.max_sample_rate and rate and rate > target.max_sample_rate:
        rate = target.max_sample_rate
    if rate and rate != audio.sample_rate:
        cmd += ["-af", f"aresample={rate}" + (":resampler=soxr" if soxr else "")]
    cmd += target.encoder_args(policy.target_kbps)
    cmd += ["-f", target.muxer, str(dest)]
    timeout = max(300.0, (audio.duration_seconds or 0.0) * 2)
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise TranscodeError("encoding timed out", "the conversion took too long") from exc
    except OSError as exc:
        raise TranscodeError(f"could not run ffmpeg: {exc}", "the converter could not be started") from exc
    if completed.returncode != 0:
        raise TranscodeError(
            f"ffmpeg failed: {completed.stderr.strip()[:300]}", "the converter could not encode the file"
        )


def decode_problems(stderr: str) -> str:
    """ffmpeg's error output from a full decode, without timestamp-only muxer notes."""
    return "\n".join(line for line in stderr.strip().splitlines() if _TIMESTAMP_ONLY not in line).strip()


def _check_length(what: str, seconds: float, source_duration: float | None) -> None:
    if source_duration and abs(seconds - source_duration) > max(_DURATION_TOLERANCE_S, source_duration * 0.001):
        raise TranscodeError(
            f"converted file {what} {seconds:.1f}s, the original {source_duration:.1f}s",
            "the converted file has the wrong length",
        )


def _verify(dest: Path, codec: str, source_duration: float | None) -> SourceAudio:
    """Check the finished file is the right codec, decodes end to end and is as long as the source.

    The length is checked twice: as the file states it, and as decoded, because a file cut
    short can still state its full length. ``-nofind_stream_info`` keeps ffmpeg from decoding
    the cover while it opens the file: a cover it cannot read would fail a good song.
    """
    try:
        converted = probe_audio(dest)
    except ProbeError as exc:
        raise TranscodeError(f"converted file is unreadable: {exc}", _UNREADABLE) from exc
    if converted.codec != codec:
        raise TranscodeError(
            f"converted file is {converted.codec or 'not audio'}, expected {codec}",
            "the converted file has the wrong format",
        )
    if converted.duration_seconds is not None:
        _check_length("lasts", converted.duration_seconds, source_duration)
    decode = ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-xerror", "-nofind_stream_info", "-i", str(dest)]
    decode += ["-map", "0:a:0", "-progress", "pipe:1", "-nostats", "-f", "null", "-"]
    try:
        completed = subprocess.run(decode, capture_output=True, text=True, timeout=600, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TranscodeError(
            f"could not check the converted file: {exc}", "the converted file could not be checked"
        ) from exc
    problems = decode_problems(completed.stderr)
    if completed.returncode != 0 or problems:
        raise TranscodeError(
            f"converted file does not decode cleanly: {problems[:300]}", "the converted file is damaged"
        )
    decoded_us = _DECODED_US.findall(completed.stdout)
    _check_length("decodes to", int(decoded_us[-1]) / 1_000_000 if decoded_us else 0.0, source_duration)
    return converted


# ── tags and art ────────────────────────────────────────────────────────────


def _retag(dest: Path, source: Path, codec: str) -> None:
    pictures = read_pictures(source)
    if codec == "opus":
        opus = OggOpus(str(dest))
        if opus.tags is None:
            opus.add_tags()
        tags: Any = opus.tags
        _scrub_vorbis(tags)
        _replaygain_to_r128(tags)
        if pictures:
            tags["METADATA_BLOCK_PICTURE"] = [_vorbis_picture(p) for p in pictures]
        opus.save()
    elif codec == "flac":
        flac = FLAC(str(dest))
        if flac.tags is None:
            flac.add_tags()
        _scrub_vorbis(flac.tags)
        flac.clear_pictures()
        for picture in pictures:
            flac.add_picture(_flac_picture(picture))
        flac.save()
    elif codec == "mp3":
        try:
            id3 = ID3(str(dest))
        except ID3NoHeaderError:
            id3 = ID3()
        for key in [
            k for k, frame in id3.items() if k.startswith("TXXX:") and _is_dropped(str(frame.desc), frame.text)
        ]:
            del id3[key]
        id3.delall("APIC")
        used: set[str] = set()
        for picture in pictures:
            # ID3 keys a picture by its description, so pictures sharing one (usually empty) would
            # replace each other and only the last would survive.
            desc, copy = picture.desc, 1
            while desc in used:
                copy += 1
                desc = f"{picture.desc} ({copy})".strip()
            used.add(desc)
            id3.add(APIC(encoding=3, mime=picture.mime, type=picture.type, desc=desc, data=picture.data))
        id3.save(str(dest), v2_version=4)
    elif codec == "aac":
        mp4 = MP4(str(dest))
        if mp4.tags is None:
            mp4.add_tags()
        mp4_tags: Any = mp4.tags
        for key in [k for k in list(mp4_tags.keys()) if k.startswith("----:") and _is_dropped(k.split(":", 2)[-1])]:
            del mp4_tags[key]
        if pictures:
            mp4_tags["covr"] = [
                MP4Cover(p.data, imageformat=MP4Cover.FORMAT_PNG if p.mime == "image/png" else MP4Cover.FORMAT_JPEG)
                for p in pictures
            ]
        mp4.save()


def _is_dropped(key: str, values: Iterable[object] = ()) -> bool:
    """Whether a copied tag is a ``nom:`` tag or a field of the source's container."""
    return key.lower().startswith(_NOM_PREFIXES) or is_container_tag(key, values)


def _scrub_vorbis(tags: Any) -> None:
    for key in [k for k in list(tags.keys()) if _is_dropped(k, tags[k])]:
        del tags[key]
    rename_foreign_names(tags)


def _replaygain_to_r128(tags: Any) -> None:
    """Rewrite ReplayGain as Opus R128 gains; Opus players ignore REPLAYGAIN_* (RFC 7845 §5.2.1)."""
    for scope in ("TRACK", "ALBUM"):
        raw = tags.get(f"REPLAYGAIN_{scope}_GAIN")
        gain = _parse_gain(raw[0] if raw else None)
        if gain is not None:
            q78 = max(-32768, min(32767, round((gain + _R128_OFFSET_DB) * 256)))
            tags[f"R128_{scope}_GAIN"] = [str(q78)]
    for key in [k for k in list(tags.keys()) if k.upper().startswith("REPLAYGAIN_")]:
        del tags[key]


def _parse_gain(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip().lower().removesuffix("db").strip()
    try:
        return float(text)
    except ValueError:
        return None


def read_pictures(path: Path) -> list[_Picture]:
    """Embedded pictures of any format mutagen reads; ``[]`` only for a file that was read and has none.

    Raises:
        TranscodeError: The file or one of its pictures could not be read, so the art would be lost.

    """
    try:
        audio = mutagen.File(str(path))
    except Exception as exc:  # mutagen raises many types
        logger.warning("[conversion] Could not read cover art from %s", path)
        raise TranscodeError(_COVER_ART, _COVER_ART) from exc
    if audio is None:
        raise TranscodeError(_COVER_ART, _COVER_ART)
    pictures: list[_Picture] = []
    if isinstance(audio, FLAC):
        pictures = [_Picture(p.data, p.mime, p.type, p.desc) for p in audio.pictures]
    elif isinstance(audio, MP4):
        covers: Any = audio.tags.get("covr", []) if audio.tags else []
        for cover in covers:
            mime = "image/png" if cover.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg"
            pictures.append(_Picture(bytes(cover), mime, 3, ""))
    elif audio.tags is not None and hasattr(audio.tags, "getall"):
        pictures = [_Picture(f.data, f.mime, int(f.type), str(f.desc)) for f in audio.tags.getall("APIC")]
    elif audio.tags is not None:
        for encoded in audio.tags.get("METADATA_BLOCK_PICTURE", []):
            try:
                picture = Picture(base64.b64decode(encoded))
            except Exception as exc:
                raise TranscodeError("a cover picture of the original could not be read", _COVER_ART) from exc
            pictures.append(_Picture(picture.data, picture.mime, picture.type, picture.desc))
    return pictures


def _flac_picture(picture: _Picture) -> Picture:
    flac_picture = Picture()
    flac_picture.data = picture.data
    flac_picture.mime = picture.mime
    flac_picture.type = picture.type
    flac_picture.desc = picture.desc
    return flac_picture


def _vorbis_picture(picture: _Picture) -> str:
    return base64.b64encode(_flac_picture(picture).write()).decode("ascii")
