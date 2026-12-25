"""The sentence a client may read for a failed file operation; the operating system's text stays in the log."""

from __future__ import annotations

from nomarr.helpers.constants.file_failure_text import FILE_FAILURE_TEXT
from nomarr.helpers.fs_contract import classify_os_error


def file_failure_text(exc: OSError, default: str) -> str:
    """The fixed sentence for the kind of failure *exc* is, or *default* when no kind has one."""
    return FILE_FAILURE_TEXT.get(classify_os_error(exc), default)
