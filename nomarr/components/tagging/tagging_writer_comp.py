"""Format-aware tag writers with atomic safe-write support."""

from __future__ import annotations

import contextlib
import json
from typing import TYPE_CHECKING, cast

import mutagen
from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TALB, TCON, TIT2, TPE1, TXXX, ID3NoHeaderError
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis

from nomarr.components.conversion.conversion_note_comp import read_conversion_note
from nomarr.components.tagging.safe_write_comp import SafeWriteResult, safe_write_tags
from nomarr.helpers.constants.audio_extensions import AUDIO_EXTENSIONS
from nomarr.helpers.constants.file_tags import CONVERSION_NOTE_NAME, ITUNES_FREEFORM_PREFIX
from nomarr.helpers.fs_contract import FsFact
from nomarr.helpers.tag_key_mapping import vorbis_key

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

    from nomarr.helpers.dataclasses.tags_dataclass import Tags
    from nomarr.helpers.dto.path_dto import LibraryPath


def _to_text_value(value: object) -> str:
    """Convert a tag value to a stable, locale-independent text representation."""
    if isinstance(value, int | float):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, dict | list | tuple):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _ns_key(key: str, ns_prefix: str) -> str:
    """Ensure 'key' is namespaced with 'ns_prefix' exactly once."""
    if not ns_prefix:
        return key
    prefix = f"{ns_prefix}:"
    if key.startswith(prefix):
        return key
    return f"{prefix}{key}"


# Standard (non-namespaced) fields, written as the exact inverse of
# ``tag_normalization_comp``'s read maps. Keys are the names in
# ``standard_tags_comp.STANDARD_TAG_NAMES``; an empty value list removes the field.
_ID3_FRAMES = {"genre": TCON, "artist": TPE1, "album": TALB, "title": TIT2}
_MP4_ATOMS = {"genre": "\xa9gen", "artist": "\xa9ART", "album": "\xa9alb", "title": "\xa9nam"}
_MP4_ARTISTS = "----:com.apple.iTunes:ARTISTS"
_VORBIS_KEYS = {"genre": "GENRE", "artist": "ARTIST", "artists": "ARTISTS", "album": "ALBUM", "title": "TITLE"}


def _apply_standard_id3(id3: ID3, standard: Mapping[str, Sequence[str]]) -> None:
    for name, values in standard.items():
        if name == "artists":
            # The reader matches TXXX:ARTISTS in any case; replace every variant.
            for key in [
                k for k, f in id3.items() if isinstance(f, TXXX) and str(getattr(f, "desc", "")).upper() == "ARTISTS"
            ]:
                del id3[key]
            if values:
                id3.add(TXXX(encoding=3, desc="ARTISTS", text=list(values)))
            continue
        frame = _ID3_FRAMES[name]
        id3.delall(frame.__name__)
        if values:
            id3.add(frame(encoding=3, text=list(values)))


def _apply_standard_mp4(mp4_tags: Mapping[str, object], standard: Mapping[str, Sequence[str]]) -> None:
    tags = cast("dict[str, object]", mp4_tags)
    for name, values in standard.items():
        if name == "artists":
            key = _MP4_ARTISTS
            new: object = [MP4FreeForm(v.encode("utf-8")) for v in values]
        else:
            key = _MP4_ATOMS[name]
            new = list(values)
            if name == "genre":
                # A numeric ``gnre`` genre would otherwise outlive the curated one in other players.
                tags.pop("gnre", None)
        tags.pop(key, None)
        if values:
            tags[key] = new


def _apply_standard_vorbis(vorbis_tags: Mapping[str, object], standard: Mapping[str, Sequence[str]]) -> None:
    tags = cast("dict[str, object]", vorbis_tags)
    for name, values in standard.items():
        key = _VORBIS_KEYS[name]
        # Vorbis comment keys are case-insensitive; deleting removes every variant.
        if key in tags:
            del tags[key]
        if values:
            tags[key] = list(values)


class _MP3Writer:
    def __init__(self, overwrite: bool = True, ns_prefix: str = "nom") -> None:
        self.overwrite = overwrite
        self.ns_prefix = ns_prefix

    def _clear_ns(self, id3: ID3) -> None:
        """Remove existing namespaced TXXX frames if overwriting."""
        if not self.overwrite:
            return
        to_delete = []
        for key, frame in id3.items():
            if not isinstance(frame, TXXX):
                continue
            desc = getattr(frame, "desc", "")
            if not isinstance(desc, str):
                continue
            if desc.startswith(f"{self.ns_prefix}:"):
                to_delete.append(key)
        for key_to_delete in to_delete:
            with contextlib.suppress(Exception):
                del id3[key_to_delete]

    def write(
        self, path: str | Path, tags: Mapping[str, object], standard: Mapping[str, Sequence[str]] | None = None
    ) -> None:
        """Write tags as ID3 TXXX frames, plus any *standard* fields."""
        path_str = str(path)
        try:
            try:
                id3 = ID3(path_str)
            except ID3NoHeaderError:
                id3 = ID3()

            self._clear_ns(id3)

            for tag_key, tag_value in (tags or {}).items():
                ns_key = _ns_key(tag_key, self.ns_prefix)
                if isinstance(tag_value, list | tuple) and all(isinstance(x, str) for x in tag_value):
                    id3.add(TXXX(encoding=3, desc=ns_key, text=[str(x) for x in tag_value]))
                else:
                    txt = _to_text_value(tag_value)
                    id3.add(TXXX(encoding=3, desc=ns_key, text=[txt]))

            if standard:
                _apply_standard_id3(id3, standard)

            id3.save(path_str, v2_version=4)
        except MutagenError as e:
            msg = f"MP3 write failed: {e}"
            raise RuntimeError(msg) from e


class _MP4Writer:
    def __init__(self, overwrite: bool = True, ns_prefix: str = "nom") -> None:
        self.overwrite = overwrite
        self.ns_prefix = ns_prefix

    @staticmethod
    def _ff_key(ns_key: str) -> str:
        return f"{ITUNES_FREEFORM_PREFIX}{ns_key}"

    def _clear_ns(self, mp4: MP4) -> None:
        """Remove existing namespaced freeform atoms if overwriting."""
        if not self.overwrite:
            return
        if mp4.tags is None:
            return
        to_delete: Iterable[str] = [
            k
            for k in list(mp4.tags.keys())
            if isinstance(k, str) and k.startswith(f"{ITUNES_FREEFORM_PREFIX}{self.ns_prefix}:")
        ]
        for key_to_delete in to_delete:
            with contextlib.suppress(Exception):
                del mp4.tags[key_to_delete]

    def write(
        self, path: str | Path, tags: Mapping[str, object], standard: Mapping[str, Sequence[str]] | None = None
    ) -> None:
        """Write tags as iTunes freeform atoms, plus any *standard* fields."""
        path_str = str(path)
        try:
            mp4 = MP4(path_str)
            if mp4.tags is None:
                mp4.add_tags()

            self._clear_ns(mp4)

            mp4_tags = mp4.tags
            if mp4_tags is None:
                msg = f"MP4 container exposes no writable tag mapping after add_tags(): {path_str}"
                raise RuntimeError(msg)
            for tag_key, tag_value in (tags or {}).items():
                ns_key = _ns_key(tag_key, self.ns_prefix)
                atom_key = self._ff_key(ns_key)
                if isinstance(tag_value, list | tuple) and all(isinstance(x, str) for x in tag_value):
                    mp4_tags[atom_key] = [MP4FreeForm(str(x).encode("utf-8")) for x in tag_value]
                else:
                    payload = _to_text_value(tag_value).encode("utf-8")
                    mp4_tags[atom_key] = [MP4FreeForm(payload)]

            if standard:
                _apply_standard_mp4(mp4_tags, standard)

            mp4.save()
        except MutagenError as e:
            msg = f"MP4/M4A write failed: {e}"
            raise RuntimeError(msg) from e


class _VorbisWriter:
    def __init__(self, overwrite: bool = True, ns_prefix: str = "nom") -> None:
        self.overwrite = overwrite
        self.ns_prefix = ns_prefix

    @staticmethod
    def _vorbis_key(ns_key: str) -> str:
        """Convert namespaced key to Vorbis-compatible format."""
        return vorbis_key(ns_key)

    def _clear_ns(self, vorbis_file: mutagen.FileType) -> None:
        """Remove existing namespaced tags if overwriting."""
        if not self.overwrite:
            return
        if vorbis_file.tags is None:
            return

        prefix = self._vorbis_key(f"{self.ns_prefix}:")
        to_delete = [k for k in list(vorbis_file.tags.keys()) if k.upper().startswith(prefix)]

        for key_to_delete in to_delete:
            with contextlib.suppress(Exception):
                del vorbis_file.tags[key_to_delete]

    def write(
        self,
        path: str | Path,
        tags: Mapping[str, object],
        *,
        source_ext: str,
        standard: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        """Write tags as Vorbis comments (plus any *standard* fields), selecting the container from ``source_ext``."""
        path_str = str(path)
        try:
            ext = source_ext.lower()
            if ext == "flac":
                vorbis_file: mutagen.FileType = FLAC(path_str)
            elif ext == "ogg":
                # An Ogg file may hold Opus as well as Vorbis; the reader and the safe-write check
                # already follow the stream.
                try:
                    vorbis_file = OggVorbis(path_str)
                except MutagenError:
                    vorbis_file = OggOpus(path_str)
            elif ext == "opus":
                vorbis_file = OggOpus(path_str)
            else:
                msg = f"Unsupported Vorbis file type: .{ext}"
                raise RuntimeError(msg)

            if vorbis_file.tags is None:
                vorbis_file.add_tags()

            self._clear_ns(vorbis_file)

            vorbis_tags = vorbis_file.tags
            if vorbis_tags is None:
                msg = f"Vorbis container exposes no writable tag mapping after add_tags(): {path_str}"
                raise RuntimeError(msg)
            for tag_key, tag_value in (tags or {}).items():
                ns_key = _ns_key(tag_key, self.ns_prefix)
                vorbis_key = self._vorbis_key(ns_key)

                if isinstance(tag_value, list | tuple) and all(isinstance(x, str) for x in tag_value):
                    vorbis_tags[vorbis_key] = [str(x) for x in tag_value]
                else:
                    vorbis_tags[vorbis_key] = [_to_text_value(tag_value)]

            if standard:
                _apply_standard_vorbis(vorbis_tags, standard)

            vorbis_file.save()
        except MutagenError as e:
            msg = f"Vorbis write failed: {e}"
            raise RuntimeError(msg) from e


def _file_conversion_note(path: str, ext: str) -> str | None:
    """The conversion note the file carries now; ``None`` when it has none or cannot be read."""
    try:
        if ext == "mp3":
            return read_conversion_note(ID3(path))
        audio = mutagen.File(path)  # pyright: ignore[reportPrivateImportUsage]
        return read_conversion_note(audio.tags) if audio is not None else None
    except Exception:  # an unreadable note is no note; the write itself reports a broken file
        return None


class TagWriter:
    """Format-aware tag writer with namespace support and safe-write capability."""

    def __init__(self, overwrite: bool = True, namespace: str = "nom") -> None:
        self.overwrite = overwrite
        self.namespace = namespace
        self._mp3 = _MP3Writer(overwrite=overwrite, ns_prefix=namespace)
        self._mp4 = _MP4Writer(overwrite=overwrite, ns_prefix=namespace)
        self._vorbis = _VorbisWriter(overwrite=overwrite, ns_prefix=namespace)

    def _write_to_path(
        self,
        path_str: str,
        tags: Mapping[str, object],
        *,
        source_ext: str,
        standard: Mapping[str, Sequence[str]] | None = None,
        keep_conversion_note: bool = False,
    ) -> None:
        """Write tags to a temp path, dispatching on ``source_ext`` (never the temp suffix).

        The namespace is cleared first; with *keep_conversion_note* a note the file carries (and *tags* do
        not replace) is written back, for a song the database has no record of.
        """
        ext = source_ext.lower()
        if keep_conversion_note and CONVERSION_NOTE_NAME not in tags:
            kept = _file_conversion_note(path_str, ext)
            if kept is not None:
                tags = {**tags, CONVERSION_NOTE_NAME: kept}
        # Standard fields ride along only when there are some to write.
        extra: dict[str, Mapping[str, Sequence[str]]] = {"standard": standard} if standard else {}
        if ext == "mp3":
            self._mp3.write(path_str, tags, **extra)
        elif ext in ("m4a", "mp4"):
            self._mp4.write(path_str, tags, **extra)
        elif ext in ("flac", "ogg", "opus"):
            self._vorbis.write(path_str, tags, source_ext=source_ext, **extra)
        else:
            msg = f"Unsupported file type for writing: .{ext}"
            raise RuntimeError(msg)

    def write_unplaced(
        self,
        path: Path,
        tags: Tags | None,
        *,
        ext: str,
        standard: Mapping[str, Sequence[str]] | None = None,
        keep_conversion_note: bool = False,
    ) -> None:
        """Write tags into a file that is not in the library yet (a converter's temp file).

        *ext* names the audio format, since the temp file's own suffix does not. ``tags``
        ``None`` clears the namespace, as in :meth:`write`.
        """
        self._write_to_path(
            str(path),
            tags.to_dict() if tags is not None else {},
            source_ext=ext,
            standard=standard,
            keep_conversion_note=keep_conversion_note,
        )

    def write(
        self,
        path: LibraryPath,
        tags: Tags | None,
        standard: Mapping[str, Sequence[str]] | None = None,
        keep_conversion_note: bool = False,
    ) -> None:
        """Write tags directly to file (no safety verification).

        ``tags`` may be ``None`` (the strict empty state): the namespace is
        cleared and no tags are written. *standard* fields (see
        ``standard_tags_comp``) are written alongside.
        """
        if not path.is_valid():
            msg = f"Cannot write tags to invalid path ({path.status}): {path.absolute} - {path.reason}"
            raise ValueError(msg)

        self._write_to_path(
            str(path.absolute),
            tags.to_dict() if tags is not None else {},
            source_ext=str(path.absolute).lower().rsplit(".", 1)[-1],
            standard=standard,
            keep_conversion_note=keep_conversion_note,
        )

    def write_safe(
        self,
        path: LibraryPath,
        tags: Tags | None,
        library_root: Path,
        expected_mtime_ms: int,
        expected_size: int,
        standard: Mapping[str, Sequence[str]] | None = None,
        keep_conversion_note: bool = False,
    ) -> SafeWriteResult:
        """Write tags using atomic copy-modify-verify-replace to prevent corruption.

        ``tags`` may be ``None`` (the strict empty state): the namespace is
        cleared and no tags are written. *standard* fields (see
        ``standard_tags_comp``) are written in the same atomic write. A conversion note the file
        carries survives the clearing when *keep_conversion_note* is set and *tags* hold no note.
        """
        if not path.is_valid():
            if path.library_id is None:
                return SafeWriteResult(success=False, outcome="library_unresolved")
            return SafeWriteResult(
                success=False,
                fs_fact=FsFact(presence="unknown", kind="invalid_path", errno=None),
            )

        # Refuse a format Nomarr cannot write before the safe write copies the whole file
        # off the library's storage only to fail on the copy.
        if f".{str(path.absolute).lower().rsplit('.', 1)[-1]}" not in AUDIO_EXTENSIONS:
            return SafeWriteResult(success=False, outcome="probe_unsupported")

        tags_dict = tags.to_dict() if tags is not None else {}
        # Derive the source format ONCE from the original path. The temp file passed to
        # ``write_fn`` is named ``*.nomarr-tmp`` (non-audio, defect B/D-E1), so the format
        # must never be re-parsed from the temp suffix (DD v0.6 §20.7 / D-E8).
        source_ext = str(path.absolute).lower().rsplit(".", 1)[-1]

        def write_fn(temp_path: Path) -> None:
            self._write_to_path(
                str(temp_path),
                tags_dict,
                source_ext=source_ext,
                standard=standard,
                keep_conversion_note=keep_conversion_note,
            )

        return safe_write_tags(path, library_root, write_fn, expected_mtime_ms, expected_size)
