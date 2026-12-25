"""Files a browser can play: Apple Lossless is converted once to AAC and cached.

About one .m4a in seven of a measured library holds Apple Lossless (ALAC), which Chrome and Firefox
cannot decode, so those songs failed with "no supported source". The library's files are never
changed: an ALAC file is converted with ffmpeg to AAC (256 kbps, ``.m4a``) the first time it is
asked for, kept in a playback cache, and served from there with seeking. The cache keeps the files
used most recently, up to ``PLAYBACK_CACHE_BYTES``.
"""

from __future__ import annotations

import hashlib
import logging
import os
import stat
import subprocess
import threading
import uuid
from typing import TYPE_CHECKING

from nomarr.helpers.time_helper import now_s

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

PLAYBACK_CACHE_BYTES = 2 * 1024**3
TRANSCODE_CODECS = frozenset({"alac"})  # codecs common browsers cannot play
TRANSCODED_MEDIA_TYPE = "audio/mp4"
_CONTAINERS = frozenset({".m4a", ".mp4"})  # where ALAC is found
_TIMEOUT_S = 300
_WORKING_FILE_MAX_AGE_S = 2 * _TIMEOUT_S  # an unfinished copy older than this was left by a crash

_codec_cache: dict[tuple[str, int, int], str] = {}
_codec_lock = threading.Lock()


def _signature(path: Path) -> tuple[str, int, int]:
    stat = path.stat()
    return str(path), stat.st_mtime_ns, stat.st_size


def audio_codec(path: Path) -> str:
    """The first audio stream's codec name (``ffprobe``), remembered per file version."""
    key = _signature(path)
    with _codec_lock:
        if key in _codec_cache:
            return _codec_cache[key]
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name",
                "-of",
                "default=nw=1:nk=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:  # no ffprobe, or it hung: serve the file as it is
        return ""
    codec = result.stdout.strip().splitlines()[0] if result.stdout.strip() else ""
    with _codec_lock:
        _codec_cache[key] = codec
    return codec


def needs_transcode(path: Path) -> bool:
    """Whether browsers cannot play *path* as it is."""
    return path.suffix.lower() in _CONTAINERS and audio_codec(path) in TRANSCODE_CODECS


def _cached_name(path: Path) -> str:
    name, mtime, size = _signature(path)
    return hashlib.sha256(f"{name}\0{mtime}\0{size}".encode()).hexdigest()[:32] + ".m4a"


def _prune(cache_dir: Path, keep: Path, limit: int) -> None:
    """Remove the least recently used copies until the cache fits *limit*.

    Hidden ``.<uuid>.m4a`` files are conversions in progress: they are neither counted nor
    removed, unless they are older than any conversion can run, which a crash left behind.
    Files that vanish meanwhile (another request pruning too) are skipped.
    """
    now = now_s().value
    copies: list[tuple[float, int, Path]] = []
    for path in cache_dir.glob("*.m4a"):
        try:
            info = path.stat()
        except OSError:  # removed by another request since the listing
            continue
        if not stat.S_ISREG(info.st_mode):
            continue
        if path.name.startswith("."):
            if now - info.st_mtime > _WORKING_FILE_MAX_AGE_S:
                path.unlink(missing_ok=True)
            continue
        copies.append((info.st_mtime, info.st_size, path))
    total = sum(size for _, size, _ in copies)
    for _, size, old in sorted(copies):
        if total <= limit:
            break
        if old == keep:
            continue
        total -= size
        old.unlink(missing_ok=True)


def playable_file(path: Path, cache_dir: Path | None, limit: int = PLAYBACK_CACHE_BYTES) -> tuple[Path, bool]:
    """The file to serve for *path*, and whether it is a converted copy.

    Raises:
        OSError: the conversion failed.

    """
    if cache_dir is None or not needs_transcode(path):
        return path, False
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / _cached_name(path)
    if target.exists():
        os.utime(target)  # most recently used
        return target, True
    tmp = cache_dir / f".{uuid.uuid4().hex}.m4a"
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-vn",
        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-f", "mp4", str(tmp),
    ]  # fmt: skip
    try:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=_TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired as error:
            msg = f"Converting {path.name} for playback took over {_TIMEOUT_S} s"
            raise OSError(msg) from error
        if result.returncode != 0 or not tmp.exists():
            msg = f"Could not convert {path.name} for playback: {result.stderr.strip()[-300:]}"
            raise OSError(msg)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    logger.info("Converted %s (ALAC) to AAC for playback", path.name)
    _prune(cache_dir, target, limit)
    return target, True
