"""Deterministic immutable-identity task keys for library managed tasks.

Managed scan/write tasks use one shared immutable ``Library.library_uuid``
operation key so start/cancel/status/recovery/deletion all resolve the same task
id from the same persisted ``Library`` value across rename. Task
lookup/cancellation never parses or reconstructs a generated library id.

This module is a leaf (it imports no sibling ``library_svc`` modules) so the
workflow and interface layers  can import ``library_task_id``
without triggering the ``library_svc`` package ``__init__``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library

__all__ = ["CALIBRATION_APPLY_TASK_ID", "CALIBRATION_GENERATE_TASK_ID", "library_task_id", "write_tags_task_id"]

CALIBRATION_GENERATE_TASK_ID = "calibration_generate"
CALIBRATION_APPLY_TASK_ID = "calibration_apply"

_PREFIX = "library"
_DELIMITER = "-"


def _library_identity(library: Library) -> str:
    """Return the persisted immutable identity required for managed tasks."""
    if library.library_uuid is None:
        raise ValueError("Managed library tasks require a persisted library_uuid")
    return library.library_uuid


def library_task_id(library: Library, operation: str) -> str:
    """Return a deterministic, collision-safe task key for a library operation.

    The immutable persisted ``Library.library_uuid`` is the identity segment,
    so renaming the display name leaves the key unchanged. The same
    ``(library_uuid, operation)`` always yields the same key across
    start/cancel/status/recovery/deletion and workflow propagation.

    Args:
        library: Persisted domain ``Library`` whose immutable UUID owns the task.
        operation: Stable operation token shared by the matching
            start/cancel/status calls and the workflow's own task key
            (e.g. ``"scan"``).

    Returns:
        The task key string.
    """
    return f"{_PREFIX}{_DELIMITER}{operation}{_DELIMITER}{_library_identity(library)}"


def write_tags_task_id(library: Library) -> str:
    """Return the BTS task identifier for a library's tag-write task.

    Matches the identifier produced by ``TaggingFacade.start_write_tags_background``
    (``"write_tags:{library.library_uuid}"``). Kept as a shared helper so start, status,
    stop, and deletion all resolve the same task id without reconstructing the
    string at each call site.

    Args:
        library: Persisted domain ``Library`` whose immutable UUID owns the write task.

    Returns:
        The tag-write task key string.
    """
    return f"write_tags:{_library_identity(library)}"
