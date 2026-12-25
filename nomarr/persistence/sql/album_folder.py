"""What counts as an album in SQL: the folder a song's file lies in."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func


def folder_of(normalized_path: Any) -> Any:
    """The library-relative folder of *normalized_path* (a column or a literal): the album, near enough.

    A file directly in the library root has no folder; its own path stands for it, so it is an album of one.
    """
    return func.regexp_replace(normalized_path, "/[^/]*$", "")
