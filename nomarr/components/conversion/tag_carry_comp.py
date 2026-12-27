"""Carry a file's text tags into another format, and check that every one arrived.

``read_tags`` turns the tags of any file mutagen reads into one form: an ordered mapping of
canonical name to the list of its values. The names are the Vorbis comment names of Picard's tag
mapping (https://picard-docs.musicbrainz.org/en/appendices/tag_mapping.html); the MP4 and ID3
names that differ are in ``container_tags_comp.VORBIS_NAMES`` and ``_FIELDS``. A name the table does
not know keeps its own spelling (a ``TXXX`` description, an iTunes free-form name, a Vorbis field).

``put_vorbis``, ``put_id3`` and ``put_mp4`` write that form into an open tag object. A field a
native frame or atom cannot hold (a second track number, an unparsable date) goes into a ``TXXX``
frame or free-form atom of its own name, which reads back as the same field.

``tags_for_codec`` leaves out what describes the old encoding and translates ReplayGain to the
target's form. ``missing_tags`` compares by meaning: ``3/12`` is track 3 of 12, a BPM is a whole
number, ``TRACKTOTAL`` and ``TOTALTRACKS`` are one field, and a date is the same with or without
the ``T`` and ``Z`` around its time.

Not carried, because they hold no text: ID3 ``PRIV``, ``GEOB``, ``POPM``, ``SYLT``, ``CHAP``,
``CTOC`` and every other binary frame; MP4 number atoms such as ``rtng``, ``stik`` and ``pgap``,
and free-form atoms that are not text. The language code of an ID3 comment or lyrics goes too: no
other format has a place for it, and the text must keep the plain name that players look for.
"""

from __future__ import annotations

import contextlib
import logging
import re
import unicodedata
from collections import Counter
from typing import TYPE_CHECKING, Any

import mutagen
from mutagen.id3 import (
    COMM,
    ID3,
    TIPL,
    TMCL,
    TXXX,
    UFID,
    USLT,
    WXXX,
    Frames,
    ID3TimeStamp,
    PairedTextFrame,
    TextFrame,
    UrlFrame,
)
from mutagen.mp4 import MP4, MP4FreeForm

from nomarr.components.conversion.container_tags_comp import VORBIS_NAMES, foreign_names, is_container_tag

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

logger = logging.getLogger(__name__)

Tags = dict[str, list[str]]

_NOM_PREFIXES = ("nom:", "nom_")
# What a field says about the encoder that made the old file; the new encoder writes its own.
_ENCODER_NAMES = frozenset({"encoder", "encodersettings"})
# Opus gains are relative to -23 LUFS (RFC 7845); ReplayGain 2 to -18 LUFS.
_R128_OFFSET_DB = -5.0
_ITUNES = "com.apple.iTunes"
_MB_OWNER = "http://musicbrainz.org"
_PICTURE = "METADATA_BLOCK_PICTURE"

# (canonical name, ID3 text frame, MP4 atom); None: the format has no frame or atom for it and
# the field is a TXXX frame or an iTunes free-form atom.
_FIELDS: tuple[tuple[str, str | None, str | None], ...] = (
    ("TITLE", "TIT2", "\xa9nam"),
    ("ARTIST", "TPE1", "\xa9ART"),
    ("ALBUM", "TALB", "\xa9alb"),
    ("ALBUMARTIST", "TPE2", "aART"),
    ("GENRE", "TCON", "\xa9gen"),
    ("DATE", "TDRC", "\xa9day"),
    ("COMPOSER", "TCOM", "\xa9wrt"),
    ("COPYRIGHT", "TCOP", "cprt"),
    ("GROUPING", "TIT1", "\xa9grp"),
    ("ENCODEDBY", "TENC", "\xa9enc"),
    ("SUBTITLE", "TIT3", None),
    ("ARTISTSORT", "TSOP", "soar"),
    ("ALBUMARTISTSORT", "TSO2", "soaa"),
    ("TITLESORT", "TSOT", "sonm"),
    ("ALBUMSORT", "TSOA", "soal"),
    ("COMPOSERSORT", "TSOC", "soco"),
    ("CONDUCTOR", "TPE3", None),
    ("REMIXER", "TPE4", None),
    ("LYRICIST", "TEXT", None),
    ("LABEL", "TPUB", None),
    ("ISRC", "TSRC", None),
    ("LANGUAGE", "TLAN", None),
    ("MEDIA", "TMED", None),
    ("MOOD", "TMOO", None),
    ("KEY", "TKEY", None),
    ("BPM", "TBPM", None),
    ("COMPILATION", "TCMP", None),
    ("DISCSUBTITLE", "TSST", None),
    ("ORIGINALDATE", "TDOR", None),
    ("ORIGINALALBUM", "TOAL", None),
    ("ORIGINALARTIST", "TOPE", None),
    ("RELEASEDATE", "TDRL", None),
    ("MOVEMENTNAME", "MVNM", "\xa9mvn"),
    ("WORK", None, "\xa9wrk"),
    ("SHOW", None, "tvsh"),
    ("SHOWSORT", None, "sosn"),
    ("COMMENT", None, "\xa9cmt"),
    ("LYRICS", None, "\xa9lyr"),
)
_ID3_TO_NAME = {frame: name for name, frame, _ in _FIELDS if frame}
_NAME_TO_ID3 = {name: frame for name, frame, _ in _FIELDS if frame}
_MP4_TO_NAME = {atom: name for name, _, atom in _FIELDS if atom}
_NAME_TO_MP4 = {name: atom for name, _, atom in _FIELDS if atom}
_DATE_FRAMES = frozenset({"TDRC", "TDOR", "TDRL"})
_DATE_FIELDS = frozenset(_ID3_TO_NAME[frame] for frame in _DATE_FRAMES)
_ISO_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}(?::\d{2}){0,2})Z?$")
# Fields that are a number (and a total in the field after it), as TRCK, TPOS, trkn and disk hold them.
_PAIRS = {"TRACKNUMBER": "TRACKTOTAL", "DISCNUMBER": "DISCTOTAL", "MOVEMENT": "MOVEMENTTOTAL"}
_MP4_PAIRS = {"TRACKNUMBER": "TRACKTOTAL", "DISCNUMBER": "DISCTOTAL"}  # movement numbers have no atom
_MAX_ATOM_NUMBER = 0xFFFF
_NUMBER_FIELDS = frozenset(_PAIRS) | frozenset(_PAIRS.values())
_TOTAL_ALIASES = {"TOTALTRACKS": "TRACKTOTAL", "TOTALDISCS": "DISCTOTAL"}
# TIPL roles (involved people) and the canonical names they take.
_ROLES = {"arranger": "ARRANGER", "producer": "PRODUCER", "engineer": "ENGINEER", "mix": "MIXER", "dj-mix": "DJMIXER"}
_ROLE_OF = {name: role for role, name in _ROLES.items()}
_KNOWN = (
    {name for name, _, _ in _FIELDS}
    | set(_NUMBER_FIELDS)
    | set(VORBIS_NAMES.values())
    | set(_ROLES.values())
    | {"PERFORMER", "WEBSITE", "LICENSE", "YEAR", "R128_TRACK_GAIN", "R128_ALBUM_GAIN"}
)
# The ID3 and MP4 spelling of the names Vorbis comments spell differently ("MusicBrainz Album Id").
_PICARD_DESC: dict[str, str] = {}
for _alias, _canonical in VORBIS_NAMES.items():
    if _canonical not in ("ORIGINALDATE", "ORIGINALYEAR"):
        _PICARD_DESC.setdefault(
            _canonical,
            "MusicBrainz " + _alias.removeprefix("musicbrainz ").title()
            if _alias.startswith("musicbrainz ")
            else _alias.title(),
        )
_COMMENT = re.compile(r"^(COMMENT|LYRICS)(?::(.*))?$", re.DOTALL)
_TRACK_OF_TOTAL = re.compile(r"^\s*(\d+)\s*/\s*(\d*)\s*$")
_PERSON = re.compile(r"^(.*) \((.*)\)$", re.DOTALL)
CURATED_FIELDS = frozenset({"TITLE", "ARTIST", "ARTISTS", "ALBUM", "GENRE"})
"""The fields the caller's own finishing step may change on purpose."""


def _is_dropped(name: str, values: Iterable[object] = ()) -> bool:
    """Whether a field is a ``nom:`` tag, the old container's or the old encoder's own."""
    low = name.lower()
    return low.startswith(_NOM_PREFIXES) or low in _ENCODER_NAMES or is_container_tag(name, values)


def _free_name(name: str) -> str:
    """The canonical name of a TXXX description, free-form atom or Vorbis field."""
    alias = VORBIS_NAMES.get(name.lower())
    if alias is not None:
        return alias
    upper = name.upper()
    return _TOTAL_ALIASES.get(upper, upper if upper in _KNOWN else name)


class _Builder:
    """Tags in file order; spellings that differ only in case, and repeated names, share one entry."""

    def __init__(self) -> None:
        self.tags: Tags = {}
        self._spelling: dict[str, str] = {}
        self.skipped: list[str] = []

    def add(self, name: str, values: Iterable[object]) -> None:
        texts = [t for value in values for t in str(value).split("\x00") if t]
        if not texts or _is_dropped(name, texts):
            return
        spelling = self._spelling.setdefault(name.casefold(), name)
        self.tags.setdefault(spelling, []).extend(texts)

    def finish(self) -> Tags:
        """Split ``3/12`` style numbers into the number and its total."""
        for number, total in _PAIRS.items():
            for key in [k for k in self.tags if k.upper() == number]:
                kept: list[str] = []
                for value in self.tags[key]:
                    match = _TRACK_OF_TOTAL.match(value)
                    if match is None:
                        kept.append(value)
                        continue
                    kept.append(match.group(1))
                    if match.group(2):
                        found = self.tags.setdefault(total, [])
                        if match.group(2) not in found:
                            found.append(match.group(2))
                self.tags[key] = kept
        return self.tags


# ── reading ─────────────────────────────────────────────────────────────────


def read_tags(path: Path) -> tuple[Tags, list[str]]:
    """The text tags of *path* as canonical name to values, and the names of the binary fields left out.

    Raises:
        Exception: Whatever mutagen raises on a file it cannot read; the caller decides what that means.

    """
    audio: Any = mutagen.File(str(path))
    if audio is None:
        msg = "not an audio file"
        raise ValueError(msg)
    builder = _Builder()
    tags: Any = audio.tags
    if tags is None:
        pass
    elif isinstance(audio, MP4):
        _read_mp4(tags, builder)
    elif isinstance(tags, ID3):
        _read_id3(tags, builder)
    elif isinstance(tags, list) and hasattr(tags, "keys"):  # Vorbis comments: Ogg Opus/Vorbis, FLAC
        _read_vorbis(tags, builder)
    else:  # APEv2, ASF: names and text values as they are
        for key, value in tags.items():
            builder.add(_free_name(str(key)), _texts(value))
    return builder.finish(), builder.skipped


def _texts(value: object) -> list[str]:
    items = value if isinstance(value, list | tuple) else [value]
    out: list[str] = []
    for item in items:
        if isinstance(item, bytes):
            with contextlib.suppress(UnicodeDecodeError):
                out.append(item.decode("utf-8"))
        elif hasattr(item, "value"):
            out.append(str(item.value))
        else:
            out.append(str(item))
    return out


def _read_vorbis(tags: Any, builder: _Builder) -> None:
    renames = foreign_names(tags)
    for key, value in list(tags):
        if key.upper() == _PICTURE:
            continue
        name = renames.get(key.lower())
        if name is None:
            upper = key.upper()
            name = _TOTAL_ALIASES.get(upper, upper if upper in _KNOWN else key)
        builder.add(name, [value])


def _read_mp4(tags: Any, builder: _Builder) -> None:
    for key, value in tags.items():
        if key == "covr":
            continue
        if key.startswith("----:"):
            _, mean, name = key.split(":", 2)
            if any(isinstance(v, MP4FreeForm) and v.dataformat not in (0, 1) for v in value):
                builder.skipped.append(key)
                continue
            builder.add(_free_name(name) if mean == _ITUNES else key, _texts(value))
        elif key in ("trkn", "disk"):
            number, total = ("TRACKNUMBER", "TRACKTOTAL") if key == "trkn" else ("DISCNUMBER", "DISCTOTAL")
            for n, t in value:
                builder.add(number, [n] if n else [])
                builder.add(total, [t] if t else [])
        elif key == "tmpo":
            builder.add("BPM", value)
        elif key == "cpil":
            builder.add("COMPILATION", ["1" if (value[0] if isinstance(value, list) else value) else "0"])
        elif key == "gnre":
            builder.add("GENRE", [_genre_name(v) for v in value])
        elif key in _MP4_TO_NAME:
            builder.add(_MP4_TO_NAME[key], _texts(value))
        elif key == "\xa9too":
            continue  # the old encoder
        elif isinstance(value, list) and value and all(isinstance(v, str) for v in value):
            builder.add("MP4:" + key.replace("\xa9", "(c)"), value)
        else:
            builder.skipped.append(key)


def _genre_name(number: int) -> str:
    from mutagen._constants import GENRES

    return GENRES[number - 1] if 0 < number <= len(GENRES) else str(number)


def _read_id3(tags: ID3, builder: _Builder) -> None:
    people: list[tuple[str, str]] = []
    for frame in tags.values():
        if isinstance(frame, TXXX):
            _read_txxx(frame, builder)
        elif isinstance(frame, COMM | USLT):
            _read_comment(frame, builder)
        elif isinstance(frame, UFID):
            _read_ufid(frame, builder)
        elif isinstance(frame, WXXX | UrlFrame):
            _read_url(frame, builder)
        elif isinstance(frame, PairedTextFrame):
            _read_people(frame, builder, people)
        elif isinstance(frame, TextFrame):
            _read_id3_text(frame, builder)
        else:
            builder.skipped.append(frame.FrameID)
    for role, person in people:
        builder.add(_ROLES.get(role.lower(), f"TIPL:{role}"), [person])


# mutagen types its frames without their fields, so the readers below take them as Any.


def _read_txxx(frame: Any, builder: _Builder) -> None:
    builder.add(_free_name(str(frame.desc)), frame.text)


def _read_comment(frame: Any, builder: _Builder) -> None:
    base = "COMMENT" if frame.FrameID == "COMM" else "LYRICS"
    text = frame.text if base == "COMMENT" else [frame.text]
    builder.add(f"{base}:{frame.desc}" if frame.desc else base, text)


def _read_ufid(frame: Any, builder: _Builder) -> None:
    owner = str(frame.owner)
    try:
        text = frame.data.decode("utf-8")
    except UnicodeDecodeError:
        builder.skipped.append(f"UFID:{owner}")
        return
    builder.add("MUSICBRAINZ_TRACKID" if owner == _MB_OWNER else f"UFID:{owner}", [text])


def _read_url(frame: Any, builder: _Builder) -> None:
    if frame.FrameID == "WXXX":
        builder.add(f"WXXX:{frame.desc}", [frame.url])
    else:
        builder.add({"WOAR": "WEBSITE", "WCOP": "LICENSE"}.get(frame.FrameID, f"ID3:{frame.FrameID}"), [frame.url])


def _read_people(frame: Any, builder: _Builder, people: list[tuple[str, str]]) -> None:
    for role, person in frame.people:
        if frame.FrameID == "TMCL":
            builder.add("PERFORMER", [f"{person} ({role})" if role else person])
        else:
            people.append((role, person))


def _read_id3_text(frame: Any, builder: _Builder) -> None:
    fid = frame.FrameID
    if fid in ("TSSE", "TLEN", "TDEN", "TDTG", "TSIZ"):
        return  # the old encoding and the time it was made
    values = list(frame.text)
    if fid == "TCON" and any(str(v).startswith("(") for v in values):
        values = list(frame.genres)
    if fid == "TRCK":
        builder.add("TRACKNUMBER", values)
    elif fid == "TPOS":
        builder.add("DISCNUMBER", values)
    elif fid == "MVIN":
        builder.add("MOVEMENT", values)
    else:
        builder.add(_ID3_TO_NAME.get(fid, f"ID3:{fid}"), values)


# ── translating ─────────────────────────────────────────────────────────────


def tags_for_codec(tags: Tags, codec: str) -> Tags:
    """*tags* as the target format spells and keeps them.

    Left out: an iTunes gapless comment unless the target is an MP3. ReplayGain gains become Opus
    R128 gains for an Opus target (peaks have no place there) and ReplayGain for any other; the
    gain is the same, only the reference loudness differs (:data:`_R128_OFFSET_DB`).
    """
    out: Tags = {}
    for name, values in tags.items():
        upper = name.upper()
        if upper.startswith(("REPLAYGAIN_", "R128_")):
            continue
        comment = _COMMENT.match(name)
        if codec != "mp3" and comment is not None and comment.group(2) and is_container_tag(comment.group(2)):
            continue
        out[name] = values
    for scope in ("TRACK", "ALBUM"):
        gain = _gain(tags, scope)
        if gain is None:
            continue
        if codec == "opus":
            out[f"R128_{scope}_GAIN"] = [str(max(-32768, min(32767, round((gain + _R128_OFFSET_DB) * 256))))]
        else:
            out[f"REPLAYGAIN_{scope}_GAIN"] = [f"{gain:.2f} dB"]
    if codec != "opus":  # what the source itself says wins over a gain worked out above
        for name, values in tags.items():
            if name.upper().startswith("REPLAYGAIN_"):
                out[name.upper()] = values
    if codec in ("opus", "flac"):
        return _spelt_for_vorbis(out)
    if "DATE" not in out and "YEAR" in out:  # Vorbis files may say YEAR; ID3 and MP4 only have the date
        out["DATE"] = out.pop("YEAR")
    return out


def _spelt_for_vorbis(tags: Tags) -> Tags:
    """*tags* under names Vorbis comments allow: ASCII without ``=``, accents dropped, the rest as ``_``.

    A field with no name at all (a ``TXXX`` frame with an empty description) is called ``TXXX``.
    """
    out: Tags = {}
    for name, values in tags.items():
        plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
        out.setdefault(re.sub(r"[^ -<>-}]", "_", plain) or "TXXX", []).extend(values)
    return out


def _gain(tags: Tags, scope: str) -> float | None:
    """The gain in dB of ReplayGain 2 (-18 LUFS), from a ReplayGain field or else an R128 one."""
    by_name = {k.upper(): v for k, v in tags.items()}
    raw = by_name.get(f"REPLAYGAIN_{scope}_GAIN")
    if raw:
        text = str(raw[0]).strip().lower().removesuffix("db").strip()
        with contextlib.suppress(ValueError):
            return float(text)
        return None
    raw = by_name.get(f"R128_{scope}_GAIN")
    if raw:
        with contextlib.suppress(ValueError):
            return int(raw[0]) / 256 - _R128_OFFSET_DB
    return None


# ── writing ─────────────────────────────────────────────────────────────────


def put_vorbis(vorbis: Any, tags: Tags) -> None:
    """Write *tags* into Vorbis comments."""
    for name, values in tags.items():
        vorbis[name] = values


def put_id3(id3: ID3, tags: Tags) -> None:
    """Write *tags* into an ID3 tag as ID3v2.4 frames."""
    people: list[list[str]] = []
    performers: list[list[str]] = []
    for name, values in tags.items():
        if name in _PAIRS or name in _PAIRS.values():
            continue
        if name == "PERFORMER":
            for value in values:
                match = _PERSON.match(value)
                performers.append([match.group(2), match.group(1)] if match else ["", value])
        elif name in _ROLE_OF or name.startswith("TIPL:"):
            role = _ROLE_OF.get(name) or name.removeprefix("TIPL:")
            people.extend([role, value] for value in values)
        else:
            _put_id3_field(id3, name, values)
    if people:
        id3.add(TIPL(encoding=3, people=people))
    if performers:
        id3.add(TMCL(encoding=3, people=performers))
    for number, total in _PAIRS.items():
        _put_id3_number(id3, tags, number, total)


def _txxx(id3: ID3, desc: str, values: list[str]) -> None:
    key = f"TXXX:{desc}"
    if key in id3:
        id3[key].text.extend(values)
    else:
        id3.add(TXXX(encoding=3, desc=desc, text=list(values)))


def _put_id3_number(id3: ID3, tags: Tags, number: str, total: str) -> None:
    numbers = list(dict.fromkeys(tags.get(number, ())))
    totals = list(dict.fromkeys(tags.get(total, ())))
    frame = {"TRACKNUMBER": "TRCK", "DISCNUMBER": "TPOS", "MOVEMENT": "MVIN"}[number]
    if not numbers:
        if totals:
            _txxx(id3, total, totals)
        return
    text = numbers[0] + (f"/{totals[0]}" if totals else "")
    id3.add(Frames[frame](encoding=3, text=[text]))
    if numbers[1:]:
        _txxx(id3, number, numbers[1:])
    if totals[1:]:
        _txxx(id3, total, totals[1:])


def _put_id3_field(id3: ID3, name: str, values: list[str]) -> None:
    frame_id = _NAME_TO_ID3.get(name)
    comment = _COMMENT.match(name)
    if frame_id is not None and name not in ("COMMENT", "LYRICS"):
        if frame_id in _DATE_FRAMES:
            if odd := [v for v in values if not _is_timestamp(v)]:
                _txxx(id3, name, odd)
            values = [_plain_time(v) for v in values if v not in odd]
        if values:
            id3.add(Frames[frame_id](encoding=3, text=list(values)))
    elif comment is not None:
        _put_id3_comment(id3, name, comment, values)
    elif name == "MUSICBRAINZ_TRACKID":
        id3.add(UFID(owner=_MB_OWNER, data=values[0].encode("utf-8")))
        if values[1:]:
            _txxx(id3, _PICARD_DESC[name], values[1:])
    elif name.startswith("UFID:"):
        id3.add(UFID(owner=name[5:], data=values[0].encode("utf-8")))
        if values[1:]:
            _txxx(id3, name, values[1:])
    elif name == "WEBSITE":
        for value in values:
            id3.add(Frames["WOAR"](url=value))
    elif name == "LICENSE":
        id3.add(Frames["WCOP"](url=values[0]))
        if values[1:]:
            _txxx(id3, name, values[1:])
    elif name.startswith("WXXX:"):
        id3.add(WXXX(encoding=3, desc=name[5:], url=values[0]))
        if values[1:]:
            _txxx(id3, name, values[1:])
    elif name.startswith("ID3:") and _put_id3_other(id3, name[4:], values):
        return
    else:
        _txxx(id3, _PICARD_DESC.get(name, name), values)


def _put_id3_comment(id3: ID3, name: str, match: re.Match[str], values: list[str]) -> None:
    desc = match.group(2) or ""
    if match.group(1) == "COMMENT":
        id3.add(COMM(encoding=3, lang="eng", desc=desc, text=list(values)))
    else:
        id3.add(USLT(encoding=3, lang="eng", desc=desc, text=values[0]))
        if values[1:]:
            _txxx(id3, name, values[1:])


def _put_id3_other(id3: ID3, frame_id: str, values: list[str]) -> bool:
    frame = Frames.get(frame_id)
    if frame is not None and issubclass(frame, TextFrame) and frame_id != "TXXX":
        id3.add(frame(encoding=3, text=list(values)))
        return True
    if frame is not None and issubclass(frame, UrlFrame) and frame_id != "WXXX":
        id3.add(frame(url=values[0]))
        if values[1:]:
            _txxx(id3, f"ID3:{frame_id}", values[1:])
        return True
    return False


def put_mp4(mp4: Any, tags: Tags) -> None:
    """Write *tags* into MP4 tags: the atoms iTunes uses, and iTunes free-form atoms for the rest."""
    for name, values in tags.items():
        if name in _MP4_PAIRS or name in _MP4_PAIRS.values():
            continue
        if name == "BPM":
            whole = [round(float(v)) for v in values if _is_number(v)]
            if whole:
                mp4["tmpo"] = list(dict.fromkeys(whole))
            if odd := [v for v in values if not _is_number(v)]:
                _freeform(mp4, name, odd)
        elif name == "COMPILATION":
            if odd := [v for v in values if _flag(v) not in ("0", "1")]:
                _freeform(mp4, name, odd)
            if flags := [v for v in values if v not in odd]:
                mp4["cpil"] = _flag(flags[0]) == "1"
        elif name in _NAME_TO_MP4:
            mp4[_NAME_TO_MP4[name]] = list(values)
        elif name.startswith("MP4:") and len(name.replace("(c)", "\xa9")) == 8:
            mp4[name[4:].replace("(c)", "\xa9")] = list(values)
        elif name.startswith("----:"):
            mp4[name] = [MP4FreeForm(v.encode("utf-8")) for v in values]
        else:
            _freeform(mp4, _PICARD_DESC.get(name, name), values)
    for number, total in _MP4_PAIRS.items():
        _put_mp4_number(mp4, tags, number, total)


def _freeform(mp4: Any, name: str, values: list[str]) -> None:
    mp4[f"----:{_ITUNES}:{name}"] = [MP4FreeForm(v.encode("utf-8")) for v in values]


def _put_mp4_number(mp4: Any, tags: Tags, number: str, total: str) -> None:
    """``trkn`` or ``disk`` holds one whole number and one whole total; anything else is a free-form atom."""
    values = [list(dict.fromkeys(tags.get(name, ()))) for name in (number, total)]
    pair: list[int] = []
    for items in values:
        fits = bool(items) and items[0].isdigit() and int(items[0]) <= _MAX_ATOM_NUMBER
        pair.append(int(items[0]) if fits else 0)
        # In the atom 0 means "none": true of a total, but a track 0 the file really has is kept as text.
        if fits and (pair[-1] or items is values[1]):
            items.pop(0)
    if any(pair):
        mp4["trkn" if number == "TRACKNUMBER" else "disk"] = [(pair[0], pair[1])]
    for name, items in zip((number, total), values, strict=True):
        if items:
            _freeform(mp4, name, items)


# ── checking ────────────────────────────────────────────────────────────────


def _is_number(value: str) -> bool:
    """Whether a BPM fits the number atom an MP4 has for it."""
    try:
        return 0 <= float(value) <= _MAX_ATOM_NUMBER
    except ValueError:
        return False


def _plain_time(value: str) -> str:
    """A date as ID3 spells it: iTunes' ``2010-02-03T08:00:00Z`` is ``2010-02-03 08:00:00``."""
    return _ISO_TIME.sub(r"\1 \2", value)


def _is_timestamp(value: str) -> bool:
    plain = _plain_time(value)
    return str(ID3TimeStamp(plain)) == plain


def _flag(value: str) -> str:
    low = value.strip().lower()
    return "1" if low in ("1", "true", "yes") else "0" if low in ("0", "false", "no") else value


def _meaning(name: str, values: list[str]) -> list[str]:
    """The values of one field with the spelling taken out, sorted."""
    if name in _NUMBER_FIELDS:
        numbers = {int(v) if v.strip().isdigit() else v for v in values}
        # "3/0" has no total; a track or disc 0 is a number like any other.
        return sorted(str(n) for n in numbers if n != 0 or name in _PAIRS)
    if name == "BPM":
        return sorted(str(round(float(v))) if _is_number(v) else v for v in values)
    if name == "COMPILATION":
        return sorted({_flag(v) for v in values})
    if name in _DATE_FIELDS:
        return sorted(_plain_time(v) for v in values)
    return sorted(values)


def _normal(tags: Tags) -> dict[str, list[str]]:
    merged: Tags = {}
    for name, values in tags.items():
        alias = VORBIS_NAMES.get(name.lower())
        key = (alias or _TOTAL_ALIASES.get(name.upper()) or name).upper()
        merged.setdefault(key, []).extend(values)
    return {key: _meaning(key, values) for key, values in merged.items()}


def missing_tags(expected: Tags, found: Tags, *, skip: Iterable[str] = ()) -> list[str]:
    """Names in *expected* whose values are not all in *found*, compared by meaning; *skip* names are not checked."""
    skipped = {s.upper() for s in skip}
    have = _normal(found)
    return [
        name
        for name, values in _normal(expected).items()
        if name not in skipped and values and Counter(values) - Counter(have.get(name, ()))
    ]
