"""What a client is told about a file Nomarr could not read, write or delete.

One fixed sentence per kind of failure (``FsErrorKind``), never the operating system's text,
which carries paths and mount details.
"""

from __future__ import annotations

FILE_FAILURE_TEXT = {
    "permission_denied": "Nomarr is not allowed to change this file",
    "storage_unavailable": "the storage did not answer; try again later",
    "transient_io": "the storage did not answer; try again later",
    "storage_full": "there is no space left on the storage",
    "read_only_fs": "the storage is read-only",
}

UNEXPECTED_FAILURE_TEXT = "an unexpected error stopped this file; see the Nomarr log"
UNREADABLE_FILE_TEXT = "the file could not be read; it may be damaged"
