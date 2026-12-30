"""File system helpers for audio file operations.

This module provides the secure, library-scoped filesystem API for Nomarr.
All path operations enforce validation to prevent traversal attacks and
ensure paths remain within configured library boundaries.

Path validation is built into this module - use these functions for all
filesystem operations involving user-provided paths.

SECURITY NOTE:
CodeQL will flag path operations in this module as "Uncontrolled data used in path expression".
These are false positives - this module IS the security validation layer.
All external callers must pass paths through resolve_library_path() or validate_library_path()
before filesystem operations. See .github/codeql/codeql-config.yml for suppression rationale.
"""

from __future__ import annotations

import logging
import os
import stat
from pathlib import Path, PurePath

from nomarr.helpers.constants.audio_extensions import AUDIO_EXTENSIONS, CONVERSION_IN_PROGRESS_MARK
from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.fs_contract import canonicalize, fact_from_error, probe_fact

logger = logging.getLogger(__name__)


def validate_library_path(file_path: str, library_path: str) -> str:
    """Validate that a file path is within the configured library directory.

    This is a thin wrapper around resolve_library_path that ensures:
    1. Path is within library boundary (prevents traversal attacks)
    2. Path exists as a file

    Args:
        file_path: User-provided file path (absolute or relative)
        library_path: Configured library root directory

    Returns:
        Absolute, normalized file path within library

    Raises:
        ValueError: If the path leaves the library boundary, or fails structural
            validation (traversal component, NUL byte, invalid structure).
        FilesystemError: If the path cannot be resolved or accessed on disk. A
            ValueError subclass carrying the classified .fact (and derived
            .errno/.strerror) for server-side diagnosis.

    Examples:
        >>> validate_library_path("/music/song.mp3", "/music")
        "/music/song.mp3"

        >>> validate_library_path("../../etc/passwd", "/music")
        ValueError: Access denied

        >>> validate_library_path("/music/../etc/passwd", "/music")
        ValueError: Access denied

    """
    # Delegate to resolve_library_path for consistent validation
    resolved = resolve_library_path(library_root=library_path, user_path=file_path, must_exist=True, must_be_file=True)
    return str(resolved)


def resolve_library_path(
    library_root: str | Path,
    user_path: str | Path,
    must_exist: bool = True,
    must_be_file: bool | None = None,
) -> Path:
    r"""Safely resolve and validate a path within the library root.

    This function prevents path traversal attacks using CodeQL's recommended pattern
    with structural validation (no character whitelists - supports Unicode/kanji):
    1. Convert library_root to absolute path string using os.path.abspath()
    2. Structural pre-validation using pathlib.PurePath (before join):
       - Reject absolute paths
       - Reject ".." in any path component
       - Reject NUL bytes
    3. Join and normalize with os.path.normpath(os.path.join(base, user_path))
    4. Verify result is within base with prefix check (fullpath.startswith(base + os.sep))
    5. Convert to Path after validation for type checks
    6. Optionally validate existence and file/directory type

    Structural blacklist (no character restrictions):
    - Absolute paths (PurePath.is_absolute())
    - Parent directory traversal (any ".." in PurePath.parts)
    - NUL bytes (\x00)

    Args:
        library_root: Configured library root directory
        user_path: User-provided path (must be relative, no traversal)
        must_exist: If True, require path to exist (default: True)
        must_be_file: If True, require file; if False, require directory; if None, allow either

    Returns:
        Resolved absolute Path within library root

    Raises:
        ValueError: If structural or config validation fails (absolute path,
            traversal component, NUL byte, containment violation, unconfigured
            root, or wrong file/directory type) — generic message to prevent
            information leakage.
        FilesystemError: If a filesystem operation fails (canonicalisation,
            presence probe, or type check). A ValueError subclass carrying the
            classified .fact (and derived .errno/.strerror) for server-side
            diagnosis.

    Examples:
        >>> resolve_library_path("/music", "album/song.mp3", must_be_file=True)
        Path("/music/album/song.mp3")

        >>> resolve_library_path("/music", "アーティスト/曲.mp3", must_be_file=True)
        Path("/music/アーティスト/曲.mp3")

        >>> resolve_library_path("/music", "../../../etc/passwd")
        ValueError: Access denied

        >>> resolve_library_path("/music", "album", must_be_file=False)
        Path("/music/album")

    """
    if not library_root:
        msg = "Library root not configured"
        raise ValueError(msg)

    # Step 1: Convert library_root to absolute path string (CodeQL pattern)
    try:
        base = os.path.abspath(str(library_root))
    except (OSError, ValueError) as e:
        logger.warning(f"[security] Failed to resolve library root {library_root!r}: {e}")
        msg = "Invalid library configuration"
        raise ValueError(msg) from e

    # Step 2: Convert user_path to string
    user_path_string = str(user_path)

    # Step 2a: STRUCTURAL PRE-JOIN VALIDATION
    # Use PurePath for structural analysis without filesystem access
    # This satisfies CodeQL's requirement to validate BEFORE filesystem operations

    # Reject NUL bytes (can cause issues with filesystem operations)
    if "\x00" in user_path_string:
        logger.warning(f"[security] NUL byte detected in path: {user_path_string!r}")
        msg = "Access denied"
        raise ValueError(msg)

    # Build PurePath for structural validation (platform-independent)
    try:
        pure_path = PurePath(user_path_string)
    except (ValueError, TypeError) as e:
        logger.warning(f"[security] Invalid path structure: {user_path_string!r}: {e}")
        msg = "Access denied"
        raise ValueError(msg) from e

    # Reject absolute paths
    if pure_path.is_absolute():
        logger.warning(f"[security] Absolute path rejected: {user_path_string!r}")
        msg = "Access denied"
        raise ValueError(msg)

    # Reject any path component that is exactly ".."
    if ".." in pure_path.parts:
        logger.warning(f"[security] Path traversal component '..' detected in: {user_path_string!r}")
        msg = "Access denied"
        raise ValueError(msg)

    # Step 3: Join and normalize (CodeQL pattern)
    try:
        fullpath = os.path.normpath(os.path.join(base, user_path_string))
    except (OSError, ValueError) as e:
        logger.warning(f"[security] Failed to join paths {base!r} + {user_path_string!r}: {e}")
        msg = "Access denied"
        raise ValueError(msg) from e

    # Step 4: Verify fullpath is within base boundary (CodeQL pattern)
    # Must check: fullpath == base OR fullpath.startswith(base + os.sep)
    if fullpath != base and not fullpath.startswith(base + os.sep):
        logger.warning(
            f"[security] Path traversal attempt: {user_path_string!r} resolved outside library {library_root!r}",
        )
        msg = "Access denied"
        raise ValueError(msg)

    # Step 6: Convert to Path and resolve symlinks for canonical path validation
    candidate = Path(fullpath)
    # Canonicalize both base and candidate by resolving symlinks. Every failure is
    # normalised to ``OSError`` by ``canonicalize`` and classified into an ``FsFact``.
    try:
        resolved_base = canonicalize(base, strict=True)
    except OSError as exc:
        logger.warning(f"[security] Failed to resolve library root {base!r}: {exc}")
        msg = "Access denied"
        raise FilesystemError(msg, fact=fact_from_error(exc, path=base)) from exc

    try:
        resolved_candidate = canonicalize(candidate, strict=must_exist)
    except OSError as exc:
        logger.warning(f"[security] Failed to resolve symlink for {candidate!r}: {exc}")
        msg = "Access denied"
        raise FilesystemError(msg, fact=fact_from_error(exc, path=candidate)) from exc

    # Ensure symlinks don't escape the root
    try:
        resolved_candidate.relative_to(resolved_base)
    except ValueError as e:
        logger.warning(
            f"[security] Symlink traversal detected: {resolved_candidate!r} is outside library {resolved_base!r}",
        )
        msg = "Access denied"
        raise ValueError(msg) from e

    # Classify presence and (when a type is required) the resource type. Presence
    # is a fact probe; the type decision uses one classified ``os.stat`` (A-B2).
    if must_exist or must_be_file is not None:
        fact = probe_fact(resolved_candidate)
        if fact.presence != "present":
            logger.debug(f"[security] Path is not accessible: {resolved_candidate}")
            msg = "Access denied"
            raise FilesystemError(msg, fact=fact) from None

        if must_be_file is not None:
            try:
                mode = os.stat(resolved_candidate).st_mode
            except OSError as exc:
                msg = "Access denied"
                raise FilesystemError(msg, fact=fact_from_error(exc, path=resolved_candidate)) from exc
            if must_be_file is True and not stat.S_ISREG(mode):
                logger.debug(f"[security] Path is not a file: {resolved_candidate}")
                msg = "Access denied"
                raise ValueError(msg)
            if must_be_file is False and not stat.S_ISDIR(mode):
                logger.debug(f"[security] Path is not a directory: {resolved_candidate}")
                msg = "Access denied"
                raise ValueError(msg)

    return resolved_candidate


def collect_audio_files(paths: list[str] | str, recursive: bool = True) -> list[str]:
    """Collect audio files from one or more paths (files or directories).

    Args:
        paths: Single path string or list of path strings
        recursive: If True, recursively scan directories. If False, only immediate children.

    Returns:
        Sorted list of absolute path strings for audio files (deduplicated).

    Note:
        This function returns raw strings. Callers must validate these paths
        into LibraryPath objects using build_library_path_from_input() or
        build_library_path_from_db() before performing file operations.

    """
    # Normalize to list
    if isinstance(paths, str):
        paths = [paths]

    files = []
    for path_str in paths:
        path = Path(path_str)

        if not path.exists():
            continue  # Skip non-existent paths

        if path.is_file():
            # Single file - check if it's audio
            if is_audio_file(path.name):
                files.append(str(path.resolve()))
        elif path.is_dir():
            # Directory - find all audio files
            if recursive:
                for ext in AUDIO_EXTENSIONS:
                    files.extend([str(p.resolve()) for p in path.rglob(f"*{ext}") if is_audio_file(p.name)])
            else:
                for ext in AUDIO_EXTENSIONS:
                    files.extend([str(p.resolve()) for p in path.glob(f"*{ext}") if is_audio_file(p.name)])

    # Deduplicate and sort
    return sorted(set(files))


def is_audio_file(path: str) -> bool:
    """Check if a file path is a supported audio file.

    Args:
        path: File path to check

    Returns:
        True if the file extension is in AUDIO_EXTENSIONS and the name is neither a macOS ``._`` resource-fork
        sidecar (it carries the audio's extension, but holds no audio) nor another program's conversion in
        progress (``song.converted.opus``), False otherwise.

    """
    file = Path(path)
    return (
        file.suffix.lower() in AUDIO_EXTENSIONS
        and not file.name.startswith("._")
        and not is_unfinished_conversion(file.name)
    )


def is_unfinished_conversion(name: str) -> bool:
    """Whether *name* is another program's conversion in progress, or one that failed (``song.converted.opus``)."""
    return Path(name).stem.lower().endswith(CONVERSION_IN_PROGRESS_MARK)
