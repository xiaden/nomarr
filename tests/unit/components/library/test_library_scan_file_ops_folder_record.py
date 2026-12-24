"""The library root gets no folder-cache record; every other folder does.

The root's relative path is "", which a folder record cannot hold, so the root is never marked
reconciled. Its files are scanned either way; only the quick-scan cache record is skipped.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_scan_file_ops_comp import save_folder_record


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("A quick scan may skip a folder whose modified time and audio file count are unchanged")
@pytest.mark.unit
def test_other_folders_get_their_record() -> None:
    db = MagicMock()
    library = MagicMock()
    save_folder_record(db, library, "Artist/Album", mtime=5, file_count=12)
    (saved_library, folder), _ = db.library.save_library_folder.call_args
    assert saved_library is library
    assert (folder.path, folder.mtime, folder.file_count) == ("Artist/Album", 5, 12)
