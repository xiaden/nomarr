"""Where Lidarr keeps a file Nomarr knows, and the other way round.

Lidarr and Nomarr often mount the same music at different paths (``/data/media/music/Music``
in Lidarr, ``/music`` in Nomarr). A path map of ``lidarr:nomarr`` prefix pairs says how; with
none, a Nomarr file is looked for under each of Lidarr's root folders, by its library-relative
path.
"""

from __future__ import annotations

import unicodedata


def parse_path_map(text: str | None) -> tuple[tuple[str, str], ...]:
    """``"/data/music:/music, /a:/b"`` as ``((lidarr, nomarr), ...)``; longest Lidarr prefix first.

    Raises:
        ValueError: An entry is not a ``lidarr:nomarr`` pair of absolute paths.

    """
    pairs: list[tuple[str, str]] = []
    for raw in (text or "").split(","):
        entry = raw.strip()
        if not entry:
            continue
        lidarr, sep, nomarr = entry.partition(":")
        lidarr, nomarr = lidarr.strip().rstrip("/"), nomarr.strip().rstrip("/")
        if not sep or not lidarr.startswith("/") or not nomarr.startswith("/"):
            msg = f"Path mapping entry {entry!r} must look like /path/in/lidarr:/path/in/nomarr"
            raise ValueError(msg)
        pairs.append((lidarr, nomarr))
    return tuple(sorted(pairs, key=lambda p: -len(p[0])))


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def lidarr_paths_for(
    nomarr_path: str,
    library_root: str,
    path_map: tuple[tuple[str, str], ...],
    root_folders: list[str],
    *,
    nfc: bool = True,
) -> list[str]:
    """Where Lidarr may hold *nomarr_path* (a file or a folder in a library), best first.

    The path map decides when it covers the path; with no map, the library-relative path is
    looked for under each of Lidarr's root folders. With *nfc* each path is NFC-normalised for
    comparing with Lidarr's paths; without it the path keeps the bytes Nomarr has, which is the
    form to send to Lidarr (a library stored as NFD would not be found under the NFC spelling).
    """
    out: list[str] = []
    for lidarr_prefix, nomarr_prefix in path_map:
        if _under(nomarr_path, nomarr_prefix):
            out.append(lidarr_prefix + nomarr_path[len(nomarr_prefix) :])
    root = library_root.rstrip("/")
    if not path_map and _under(nomarr_path, root):
        rel = nomarr_path[len(root) :].lstrip("/")
        out.extend(f"{folder.rstrip('/')}/{rel}".rstrip("/") for folder in root_folders)
    found = list(dict.fromkeys(out))
    return [unicodedata.normalize("NFC", p) for p in found] if nfc else found
