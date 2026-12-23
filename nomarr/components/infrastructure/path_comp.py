import os
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from nomarr.components.library.library_records_comp import find_library_containing_path, get_library_by_name
from nomarr.helpers.dto.path_dto import LibraryPath, PathStatus
from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.files_helper import is_audio_file
from nomarr.helpers.fs_contract import FsFact, canonicalize, fact_from_error

if TYPE_CHECKING:
    from collections.abc import Iterable

    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
    from nomarr.persistence.db import Database

_ConfigStatus = Literal["valid", "invalid_config"]


def _derive_status(
    *,
    config_status: _ConfigStatus,
    config_reason: str | None,
    fs_fact: FsFact | None,
) -> tuple[PathStatus, str | None]:
    """Single producer of the derived ``status``/``reason`` view (D-B1, SEAM-3).

    ``invalid_config`` is reserved for config/semantic conditions provable without
    touching the filesystem; any filesystem fact downgrades an otherwise-valid
    config mapping to ``"unknown"``.
    """
    if config_status != "valid":
        return "invalid_config", config_reason
    if fs_fact is not None:
        return "unknown", fs_fact.detail
    return "valid", None


def _build_path(
    *,
    relative: str,
    absolute: Path,
    library_id: str | None,
    config_status: _ConfigStatus = "valid",
    config_reason: str | None = None,
    fs_fact: FsFact | None = None,
) -> LibraryPath:
    """Construct a ``LibraryPath`` through the single derivation helper."""
    status, reason = _derive_status(
        config_status=config_status,
        config_reason=config_reason,
        fs_fact=fs_fact,
    )
    return LibraryPath(
        relative=relative,
        absolute=absolute,
        library_id=library_id,
        status=status,
        reason=reason,
        fs_fact=fs_fact,
    )


def build_library_path_from_input(raw_path: str, db: Database) -> LibraryPath:
    """Build LibraryPath from user input (API, CLI, etc.).

    This is the primary entry point for external path inputs. Resolution is
    config/semantic-only: it validates the path against the current library
    configuration and classifies any filesystem failure into ``fs_fact`` rather
    than probing for existence.
    - "valid": Path is within a library root and no filesystem fact applies
    - "invalid_config": Path is outside all configured library roots, is not an
      audio path, or is no longer relative to its root
    - "unknown": Config mapping looks okay but a filesystem fact was observed

    Args:
        raw_path: Raw file path from user input (absolute or relative)
        db: Database instance to look up library configuration

    Returns:
        LibraryPath with derived status and structured filesystem fact

    """
    # Canonicalise the input path; a filesystem failure is a typed fact, not a leak.
    try:
        absolute = canonicalize(raw_path, strict=False)
    except OSError as exc:
        return _build_path(
            relative="",
            absolute=Path(raw_path),
            library_id=None,
            fs_fact=fact_from_error(exc, path=raw_path),
        )

    # Find which library contains this path
    try:
        library = find_library_containing_path(db, str(absolute))
    except FilesystemError as exc:
        return _build_path(relative="", absolute=absolute, library_id=None, fs_fact=exc.fact)

    if not library:
        return _build_path(
            relative="",
            absolute=absolute,
            library_id=None,
            config_status="invalid_config",
            config_reason="Path is outside all configured library roots",
        )

    return _build_path_within_library(absolute, library.name, library.root_path)


def build_library_path_in_library(
    raw_path: str,
    library_name: str,
    library_root: str,
    *,
    canonical_root: Path | None = None,
) -> LibraryPath:
    """Build LibraryPath for a path that is checked against ONE already-known library.

    Same resolution and statuses as :func:`build_library_path_from_input` once the
    owning library is known, but it reads no database: a caller that holds the library
    (a scan walking one library, a worker holding the song's identity) passes its name
    and root instead of making every path look the whole library list up again.

    Args:
        raw_path: Raw file path (absolute or relative)
        library_name: Natural library ``name`` recorded as ``library_id``
        library_root: The library's configured ``root_path``
        canonical_root: ``library_root`` already canonicalised by the caller, so a
            loop over many paths canonicalises the root once. When ``None`` it is
            canonicalised here.

    Returns:
        LibraryPath with derived status and structured filesystem fact

    """
    try:
        absolute = canonicalize(raw_path, strict=False)
    except OSError as exc:
        return _build_path(
            relative="",
            absolute=Path(raw_path),
            library_id=None,
            fs_fact=fact_from_error(exc, path=raw_path),
        )
    return _build_path_within_library(absolute, library_name, library_root, canonical_root)


def _build_path_within_library(
    absolute: Path,
    library_name: str,
    root_path: str,
    canonical_root: Path | None = None,
) -> LibraryPath:
    """Relate an already-canonical ``absolute`` path to its owning library's root."""
    if canonical_root is None:
        try:
            canonical_root = canonicalize(root_path, strict=False)
        except OSError as exc:
            return _build_path(
                relative="",
                absolute=absolute,
                library_id=library_name,
                fs_fact=fact_from_error(exc, path=root_path),
            )

    try:
        relative_path = absolute.relative_to(canonical_root)
        relative_str = str(relative_path).replace("\\", "/")  # Normalize to forward slashes
    except ValueError:
        return _build_path(
            relative="",
            absolute=absolute,
            library_id=library_name,
            config_status="invalid_config",
            config_reason=f"Path not relative to library root: {canonical_root}",
        )

    # Supported audio format is a config/semantic property (extension-only).
    if not is_audio_file(str(absolute)):
        return _build_path(
            relative=relative_str,
            absolute=absolute,
            library_id=library_name,
            config_status="invalid_config",
            config_reason="Not a supported audio file format",
        )

    return _build_path(relative=relative_str, absolute=absolute, library_id=library_name)


def build_library_path_from_db(
    stored_path: str,
    db: Database,
    library_id: str | None = None,
) -> LibraryPath:
    """Build LibraryPath from database-stored path.

    This is used when reading paths from queue tables, the file collection, etc.
    The stored path may be absolute or relative depending on storage format.

    This function re-validates stored paths against the CURRENT configuration,
    detecting cases where config has changed (library root moved/changed).
    Resolution is config/semantic-only: it never probes for file existence, so a
    config-resolvable path is ``valid`` regardless of any filesystem condition,
    which is instead carried in ``fs_fact``.

    Args:
        stored_path: Path as stored in database (may be relative or absolute)
        db: Database instance to look up current library configuration
        library_id: Optional natural library ``name`` if known from DB join

    Returns:
        LibraryPath with status reflecting current config validity

    """
    # If we have a library name, fetch that library's configuration
    if library_id:
        library = get_library_by_name(db, library_id)
        if not library or not library.is_enabled:
            # Library was disabled or deleted
            return _build_path(
                relative=stored_path,
                absolute=Path(stored_path),
                library_id=library_id,
                config_status="invalid_config",
                config_reason=f"Library {library_id} is disabled or no longer exists",
            )

        try:
            library_root = canonicalize(library.root_path, strict=False)
        except OSError as exc:
            return _build_path(
                relative=stored_path,
                absolute=Path(stored_path),
                library_id=library_id,
                fs_fact=fact_from_error(exc, path=library.root_path),
            )

        # stored_path might be relative or absolute
        absolute_raw = stored_path if Path(stored_path).is_absolute() else str(library_root / stored_path)
        try:
            absolute = canonicalize(absolute_raw, strict=False)
        except OSError as exc:
            return _build_path(
                relative=stored_path,
                absolute=Path(absolute_raw),
                library_id=library_id,
                fs_fact=fact_from_error(exc, path=absolute_raw),
            )

        # Verify it's still within the library root
        try:
            relative_path = absolute.relative_to(library_root)
            relative_str = str(relative_path).replace("\\", "/")
        except ValueError:
            return _build_path(
                relative=stored_path,
                absolute=absolute,
                library_id=library_id,
                config_status="invalid_config",
                config_reason=f"Path no longer within library root: {library_root}",
            )

    else:
        # No library_id provided, need to find which library contains this path
        try:
            absolute = canonicalize(stored_path, strict=False)
        except OSError as exc:
            return _build_path(
                relative=stored_path,
                absolute=Path(stored_path),
                library_id=None,
                fs_fact=fact_from_error(exc, path=stored_path),
            )

        try:
            found = find_library_containing_path(db, str(absolute))
        except FilesystemError as exc:
            return _build_path(relative=stored_path, absolute=absolute, library_id=None, fs_fact=exc.fact)

        if not found:
            return _build_path(
                relative=stored_path,
                absolute=absolute,
                library_id=None,
                config_status="invalid_config",
                config_reason="Stored path is outside all configured library roots",
            )

        try:
            library_root = canonicalize(found.root_path, strict=False)
        except OSError as exc:
            return _build_path(
                relative=stored_path,
                absolute=absolute,
                library_id=found.name,
                fs_fact=fact_from_error(exc, path=found.root_path),
            )

        try:
            relative_path = absolute.relative_to(library_root)
            relative_str = str(relative_path).replace("\\", "/")
        except ValueError:
            return _build_path(
                relative=stored_path,
                absolute=absolute,
                library_id=found.name,
                config_status="invalid_config",
                config_reason=f"Stored path not relative to library root: {library_root}",
            )

        library_id = found.name

    return _build_path(relative=relative_str, absolute=absolute, library_id=library_id)


def build_library_path_for_song(stored_path: str, library: LibraryIdentity | None, db: Database) -> LibraryPath:
    """Build LibraryPath for a claimed song's stored path, reading the database only when needed.

    A claimed song's identity carries its library's name and root, so the usual path is
    checked against them alone. A path that root does not contain (the library moved since
    the claim), or an identity without them, falls back to :func:`build_library_path_from_db`,
    which finds the owner in the current library list.
    """
    if library is not None and library.name and library.root_path:
        library_path = build_library_path_in_library(stored_path, library.name, library.root_path)
        if library_path.is_valid():
            return library_path
    return build_library_path_from_db(stored_path, db)


def get_library_root(library_path: LibraryPath, db: Database) -> Path | None:
    """Get the library root path for a given LibraryPath.

    Args:
        library_path: A validated LibraryPath
        db: Database instance

    Returns:
        Path to library root, or None if library_id is unknown or library not found

    """
    if not library_path.library_id:
        return None

    library = get_library_by_name(db, library_path.library_id)
    if not library:
        return None

    return Path(library.root_path).resolve()


def any_library_folder_unavailable(stored_paths: Iterable[str], db: Database) -> bool:
    """Whether the library folder of any of these stored paths is really unavailable.

    A folder is unavailable when it is missing, cannot be listed (``OSError``), or is empty: an
    unmounted disk leaves an empty mount point. Each path is matched to the most specific library
    root containing it (a library nested in another is its own folder). A path no configured
    library contains says nothing about a disk, so it does not count. Each library folder is
    looked at once.
    """
    try:
        roots = sorted(
            (
                canonicalize(library.root_path, strict=False)
                for library in db.library.list_libraries(enabled_only=False)
            ),
            key=lambda root: len(root.parts),
            reverse=True,
        )
        checked: set[Path] = set()
        for stored_path in stored_paths:
            path = canonicalize(stored_path, strict=False)
            root = next((r for r in roots if path.is_relative_to(r)), None)
            if root is None or root in checked:
                continue
            try:
                with os.scandir(root) as entries:
                    has_entries = next(entries, None) is not None
            except OSError:
                return True
            if not has_entries:
                return True
            checked.add(root)
    except OSError:
        return True
    return False
