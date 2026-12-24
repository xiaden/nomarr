"""The library root gets no folder-cache record; every other folder does.

The root's relative path is "", which a folder record cannot hold, so the root is never marked
reconciled. Its files are scanned either way; only the quick-scan cache record is skipped.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.library.library_scan_file_ops_comp import save_folder_record


@pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
@pytest.mark.unit
@pytest.mark.proves("The library root has no record")
def test_the_library_root_has_no_folder_record() -> None:
    db = MagicMock()
    save_folder_record(db, MagicMock(), "", mtime=1, file_count=1)
    db.library.save_library_folder.assert_not_called()


@pytest.mark.spec("20261221-061020-folder-scan-records-are-stored-per-library-path-and-stale-ones-are-remov")
@pytest.mark.unit
@pytest.mark.proves("holding modification time and file count")
def test_other_folders_get_their_record() -> None:
    db = MagicMock()
    library = MagicMock()
    save_folder_record(db, library, "Artist/Album", mtime=5, file_count=12)
    (saved_library, folder), _ = db.library.save_library_folder.call_args
    assert saved_library is library
    assert (folder.path, folder.mtime, folder.file_count) == ("Artist/Album", 5, 12)
