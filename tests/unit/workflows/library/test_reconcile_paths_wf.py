"""Tests for ``nomarr.workflows.library.reconcile_paths_wf``."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.workflows.library.reconcile_paths_wf import reconcile_library_paths_workflow


def _make_library() -> Library:
    """Build a domain ``Library`` (natural identity) fixture."""
    return Library(name="Rock Library", root_path="/music")


def _song(path: str) -> Song:
    """Build the domain ``Song`` a keyset page returns."""
    return Song(
        path=path,
        normalized_path=path.lstrip("/"),
        file_size=0,
        modified_time=0,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        is_valid=True,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _serve_pages(db: MagicMock, rows: list[Song]) -> None:
    """Page *rows* (which may shrink while paging) by normalized path."""

    def page(_library: Library, *, after_normalized_path: str | None, limit: int) -> list[Song]:
        ordered = sorted(rows, key=lambda song: song.normalized_path)
        return [s for s in ordered if after_normalized_path is None or s.normalized_path > after_normalized_path][
            :limit
        ]

    db.library.list_songs_after_normalized_path.side_effect = page


class TestRealReconcileLibraryPathsWorkflow:
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_real_component_delete_invalid_is_config_semantic_only(self) -> None:
        """The workflow/component path deletes only config-invalid rows."""
        from nomarr.helpers.dto.path_dto import LibraryPath
        from nomarr.helpers.fs_contract import FsFact

        db = MagicMock()
        library = _make_library()
        rows = [_song("/config"), _song("/storage")]
        _serve_pages(db, rows)
        db.library.remove_song_by_path.side_effect = lambda path, _lib: rows.__setitem__(
            slice(None), [row for row in rows if row.path != path]
        )

        paths = {
            "/config": LibraryPath("config", Path("/music/config"), "Rock Library", "invalid_config", "bad config"),
            "/storage": LibraryPath(
                "storage",
                Path("/music/storage"),
                "Rock Library",
                "unknown",
                "unavailable",
                FsFact(kind="storage_unavailable", presence="unknown", errno=None),
            ),
        }
        with (
            patch(
                "nomarr.components.library.reconcile_paths_comp.build_library_path_from_db",
                side_effect=lambda **kwargs: paths[kwargs["stored_path"]],
            ),
        ):
            result = reconcile_library_paths_workflow(db, library, "/music", policy="delete_invalid")

        assert result["deleted_files"] == 1
        assert result["unknown_status"] == 1
        db.library.remove_song_by_path.assert_called_once_with("/config", library)

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_real_component_delete_invalid_preserves_filesystem_derived_row(self) -> None:
        """A storage-unavailable row is reported and preserved, never deleted.

        The real workflow calls the real component; only the DB boundary, the
        paged read, and path resolution are stubbed. ``remove_song_by_path`` must
        fire only for the genuine config/semantic row, even when a
        filesystem-derived row shares the batch.
        """
        from nomarr.helpers.dto.path_dto import LibraryPath
        from nomarr.helpers.fs_contract import FsFact

        db = MagicMock()
        library = _make_library()
        rows = [_song("/config"), _song("/storage")]
        _serve_pages(db, rows)

        def remove_song(path: str, _library: Library) -> None:
            rows[:] = [row for row in rows if row.path != path]

        db.library.remove_song_by_path.side_effect = remove_song

        paths = {
            "/config": LibraryPath("config", Path("/music/config"), "Rock Library", "invalid_config", "bad config"),
            "/storage": LibraryPath(
                "storage",
                Path("/music/storage"),
                "Rock Library",
                "unknown",
                "unavailable",
                FsFact(kind="storage_unavailable", presence="unknown", errno=None),
            ),
        }
        with (
            patch(
                "nomarr.components.library.reconcile_paths_comp.build_library_path_from_db",
                side_effect=lambda **kwargs: paths[kwargs["stored_path"]],
            ),
        ):
            result = reconcile_library_paths_workflow(db, library, "/music", policy="delete_invalid")

        assert result["deleted_files"] == 1
        assert result["invalid_config"] == 1
        assert result["unknown_status"] == 1
        db.library.remove_song_by_path.assert_called_once_with("/config", library)
        assert [row.path for row in rows] == ["/storage"]


class TestReconcileLibraryPathsWorkflow:
    """Tests for ``reconcile_library_paths_workflow``."""

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.parametrize("library_root", [None, ""])
    def test_raises_when_library_root_missing(self, library_root: str | None) -> None:
        """Missing library root should raise ValueError before delegation."""
        with pytest.raises(ValueError, match="Library root not configured"):
            reconcile_library_paths_workflow(
                db=MagicMock(),
                library=_make_library(),
                library_root=library_root,
            )
