"""M3U playlist construction and file output."""

from __future__ import annotations

import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any

from nomarr.components.library.library_root_comp import validate_library_root

logger = logging.getLogger(__name__)

# Characters that are unsafe in filenames on both Unix and Windows.
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def build_m3u(
    playlist_name: str,
    files: list[dict[str, Any]],
    ordered_ids: list[str],
    library_root: str,
) -> str:
    """Build M3U playlist content with paths relative to *library_root*."""
    root = library_root.replace("\\", "/").rstrip("/") + "/"
    files_by_id: dict[str, dict[str, Any]] = {str(f["id"]): f for f in files}

    lines = [
        "#EXTM3U",
        f"#PLAYLIST:{playlist_name}",
        "",
    ]

    for fid in ordered_ids:
        file_doc = files_by_id.get(fid)
        if file_doc is None:
            continue

        abs_path = str(file_doc.get("path", "")).replace("\\", "/")
        if abs_path.startswith(root):
            rel_path = abs_path[len(root) :]
        else:
            rel_path = abs_path

        artist = str(file_doc.get("artist", "Unknown"))
        title = str(file_doc.get("title", "")) or rel_path.rsplit("/", 1)[-1]
        duration_raw = file_doc.get("duration_seconds")
        duration_s = int(float(str(duration_raw))) if duration_raw is not None else -1

        lines.append(f"#EXTINF:{duration_s},{artist} - {title}")
        lines.append(rel_path)

    return "\n".join(lines) + "\n"


def save_m3u(
    library_root: str,
    m3u_output_path: str,
    playlist_name: str,
    m3u_content: str,
) -> str:
    """Write M3U content to a file inside the library.

    The file is saved as ``{library_root}/{m3u_output_path}/{safe_name}.m3u``. The root
    must exist and hold files (never created here), and the folder must lie inside it.
    """
    safe_name = _UNSAFE_FILENAME_RE.sub("_", playlist_name).strip(". ")
    if not safe_name:
        safe_name = "playlist"

    root = Path(library_root).resolve()
    # An unmounted share looks like a missing or empty root: refuse before anything is created there.
    validate_library_root(root)
    out_dir = (root / m3u_output_path).resolve()
    if not out_dir.is_relative_to(root):
        msg = "m3u_output_path must stay inside the library root"
        raise ValueError(msg)
    out_dir.mkdir(parents=True, exist_ok=True)

    out_file = out_dir / f"{safe_name}.m3u"
    # Each save writes its own short hidden file beside the target and renames it: a crash or a
    # concurrent save never leaves or truncates a half-written playlist.
    tmp_file = out_dir / f".{uuid.uuid4().hex[:12]}.tmp"
    try:
        tmp_file.write_text(m3u_content, encoding="utf-8")
        os.replace(tmp_file, out_file)
    finally:
        tmp_file.unlink(missing_ok=True)
    logger.info("[navidrome] M3U playlist saved to %s", out_file)
    return str(out_file)
