"""Filesystem browser API endpoints.

Provides safe, read-only browsing of the music library directory.
All paths are resolved and validated to prevent directory traversal attacks.

The directory scan runs in one ``asyncio.to_thread`` call; root resolution uses anyio.Path.
No sync services are called here.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import TYPE_CHECKING, Annotated, Any

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query

from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.files_helper import resolve_library_path
from nomarr.helpers.logging_helper import sanitize_exception_message
from nomarr.interfaces.api.auth import verify_session
from nomarr.interfaces.api.web.dependencies import get_config

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/file-system", tags=["File System"])


def _scan_directory(directory: Path) -> list[dict[str, str | bool]]:
    """Name and is-directory of each entry, directories first, then by case-folded name."""
    entries: list[dict[str, str | bool]] = []
    with os.scandir(directory) as scan:
        for item in scan:
            try:
                entries.append({"name": item.name, "is_dir": item.is_dir()})
            except OSError as e:
                logger.debug(f"[FS Browser] Skipping inaccessible item {item.path}: {e}")
    entries.sort(key=lambda x: (not x["is_dir"], str(x["name"]).lower()))
    return entries


@router.get("/list")
async def list_directory(
    path: Annotated[str, Query(description="Relative path from library root")] = "",
    _session: dict = Depends(verify_session),  # first: no service runs for an unauthenticated request
    config: dict = Depends(get_config),
) -> dict[str, Any]:
    """List contents of a directory within the music library."""
    library_root = config.get("library_root")
    if not library_root:
        raise HTTPException(status_code=503, detail="Library path not configured. Set library_root in config.yaml")
    try:
        requested_path = resolve_library_path(
            library_root=library_root, user_path=path, must_exist=True, must_be_file=False
        )
        library_root = await anyio.Path(library_root).resolve()
        # One scan in one worker thread: a thread hop per entry took 8.6 s for a cold
        # library root (2026-12-20).
        entries = await asyncio.to_thread(_scan_directory, requested_path)
        relative_path = str(requested_path.relative_to(library_root))
        if relative_path == ".":
            relative_path = ""
        return {"path": relative_path, "entries": entries}
    except FilesystemError as e:
        # Before ValueError (its base): the fact tells a vanished folder from a traversal rejection.
        kind = e.fact.kind
        if kind in ("resource_missing", "unconfirmed_missing"):
            logger.warning(f"[FS Browser] Directory not found for {path!r}: {e.fact.detail}")
            raise HTTPException(status_code=404, detail="Directory not found") from e
        if kind == "permission_denied":
            logger.warning(f"[FS Browser] Permission denied for {path!r}: {e.fact.detail}")
            raise HTTPException(status_code=403, detail="Permission denied") from e
        raise  # other kinds: the app-level FilesystemError handler maps them
    except ValueError as e:
        error_message = str(e)
        if "not configured" in error_message:
            status_code = 503
        elif "not found" in error_message.lower():
            status_code = 404
        elif "not a directory" in error_message.lower():
            status_code = 400
            error_message = "Path is not a directory"
        else:
            status_code = 400
            error_message = "Invalid path: directory traversal not allowed"
        logger.warning(f"[FS Browser] Path validation failed for {path!r}: {e}")
        raise HTTPException(status_code=status_code, detail=error_message) from e
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"[FS Browser] Error listing directory: {e}")
        raise HTTPException(
            status_code=500, detail=sanitize_exception_message(e, "Internal error while listing directory")
        ) from e
