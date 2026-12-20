"""Tests for ``nomarr.facades.library.admin``."""

from __future__ import annotations

from dataclasses import replace
from typing import Literal
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.library.admin import LibraryAdminMixin
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import DuplicateEntityError
from nomarr.helpers.task_ids import library_task_id, write_tags_task_id
from nomarr.services.pipeline_svc import LibraryPipelineService


class _ConcreteAdminMixin(LibraryAdminMixin):
    """Minimal concrete class for testing the mixin."""

    def __init__(self, db: MagicMock, cfg: MagicMock) -> None:
        self.db = db
        self.cfg = cfg
        self.file_watcher_service = None
        self.background_tasks = MagicMock()
        self.background_tasks.cancel_and_join.return_value = True
        self.pipeline = LibraryPipelineService(
            db=db, bts=self.background_tasks, cfg=MagicMock(), config_service=MagicMock()
        )


TEST_LIBRARY_UUID = "00000000-0000-0000-0000-000000000001"


def _make_library(
    *,
    file_write_mode: Literal["none", "minimal", "full"] = "full",
    library_auto_write: bool = False,
) -> Library:
    """Build a domain ``Library`` with its persisted UUID identity."""
    return Library(
        name="Rock Library",
        root_path="/music/rock",
        library_uuid=TEST_LIBRARY_UUID,
        is_enabled=True,
        watch_mode="off",
        file_write_mode=file_write_mode,
        library_auto_write=library_auto_write,
    )


class TestCreateLibrary:
    """Tests for ``LibraryAdminMixin.create_library``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_create_library_passes_file_write_mode(self) -> None:
        """Explicit file_write_mode should be forwarded to the component call."""
        mock_db = MagicMock()
        mock_cfg = MagicMock()
        mock_cfg.library_root = "/music"
        mock_cfg.models_dir = "/models"
        mixin = _ConcreteAdminMixin(mock_db, mock_cfg)

        with patch(
            "nomarr.facades.library.admin.create_library",
            return_value=_make_library(file_write_mode="minimal"),
        ) as mock_create_library:
            result = mixin.create_library(
                name="Rock Library",
                root_path="rock",
                file_write_mode="minimal",
            )

        mock_create_library.assert_called_once_with(
            db=mock_db,
            base_library_root="/music",
            name="Rock Library",
            root_path="rock",
            is_enabled=True,
            watch_mode="off",
            file_write_mode="minimal",
            library_auto_write=False,
        )
        assert result == _make_library(file_write_mode="minimal")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_create_library_default_file_write_mode_is_full(self) -> None:
        """Omitted file_write_mode should default to ``full``."""
        mock_db = MagicMock()
        mock_cfg = MagicMock()
        mock_cfg.library_root = "/music"
        mock_cfg.models_dir = "/models"
        mixin = _ConcreteAdminMixin(mock_db, mock_cfg)

        with patch(
            "nomarr.facades.library.admin.create_library",
            return_value=_make_library(),
        ) as mock_create_library:
            result = mixin.create_library(
                name="Rock Library",
                root_path="rock",
            )

        mock_create_library.assert_called_once_with(
            db=mock_db,
            base_library_root="/music",
            name="Rock Library",
            root_path="rock",
            is_enabled=True,
            watch_mode="off",
            file_write_mode="full",
            library_auto_write=False,
        )
        assert result == _make_library()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_create_library_does_not_provision_vectors(self) -> None:
        """Library creation no longer provisions vector collections (per-backbone is done at schema setup)."""
        mock_db = MagicMock()
        mock_cfg = MagicMock()
        mock_cfg.library_root = "/music"
        mock_cfg.models_dir = "/models"
        mixin = _ConcreteAdminMixin(mock_db, mock_cfg)

        with patch(
            "nomarr.facades.library.admin.create_library",
            return_value=_make_library(),
        ):
            result = mixin.create_library(name="Rock Library", root_path="rock")

        assert result == _make_library()


class TestUpdateLibrary:
    """Tests for ``LibraryAdminMixin.update_library``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_library_maps_duplicate_name_with_root_path_to_value_error(self) -> None:
        """A combined root/name update should expose a friendly collision error."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library),
            patch(
                "nomarr.facades.library.admin.resolve_library_root",
                return_value="/music/new",
            ),
            patch(
                "nomarr.facades.library.admin.update_library_record",
                side_effect=DuplicateEntityError("duplicate"),
            ),
            pytest.raises(ValueError, match="Library name already exists: Existing"),
        ):
            mixin.update_library(library, name="Existing", root_path="new")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_library_routes_file_write_mode_through_transition(self) -> None:
        """Explicit file_write_mode must use the atomic mode transition, not metadata."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()
        expected_result = _make_library(file_write_mode="none")

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library) as mock_get_library_or_error,
            patch.object(mixin, "update_library_metadata") as mock_update_library_metadata,
            patch.object(mixin, "update_write_mode") as mock_update_write_mode,
            patch.object(mixin, "get_library", return_value=expected_result) as mock_get_library,
        ):
            result = mixin.update_library(library, file_write_mode="none")

        mock_get_library_or_error.assert_called_once_with(library)
        mock_update_library_metadata.assert_not_called()
        mock_update_write_mode.assert_called_once_with(library, "none")
        mock_get_library.assert_called_once_with(library)
        assert result == expected_result

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_library_skips_metadata_when_only_none_values(self) -> None:
        """Metadata update should be skipped when every optional field is ``None``."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()
        expected_result = _make_library()

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library) as mock_get_library_or_error,
            patch.object(mixin, "update_library_metadata") as mock_update_library_metadata,
            patch.object(mixin, "get_library", return_value=expected_result) as mock_get_library,
        ):
            result = mixin.update_library(
                library,
                name=None,
                root_path=None,
                is_enabled=None,
                watch_mode=None,
                file_write_mode=None,
                library_auto_write=None,
            )

        mock_get_library_or_error.assert_called_once_with(library)
        mock_update_library_metadata.assert_not_called()
        mock_get_library.assert_called_once_with(library)
        assert result == expected_result

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_library_passes_library_auto_write_to_metadata(self) -> None:
        """Explicit library_auto_write should be forwarded to metadata updates."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()
        expected_result = _make_library(library_auto_write=True)

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library) as mock_get_library_or_error,
            patch.object(mixin, "update_library_metadata") as mock_update_library_metadata,
            patch.object(mixin, "get_library", return_value=expected_result) as mock_get_library,
        ):
            result = mixin.update_library(library, library_auto_write=True)

        mock_get_library_or_error.assert_called_once_with(library)
        mock_update_library_metadata.assert_called_once_with(
            library,
            name=None,
            is_enabled=None,
            watch_mode=None,
            library_auto_write=True,
        )
        mock_get_library.assert_called_once_with(library)
        assert result == expected_result


class TestUpdateWriteMode:
    """Tests for ``LibraryAdminMixin.update_write_mode``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_update_write_mode_delegates_to_persistence_intent(self) -> None:
        """The service must delegate the atomic mode transition to persistence."""
        db = MagicMock()
        db.library.change_write_mode.return_value = 4
        mixin = _ConcreteAdminMixin(db, MagicMock())
        library = _make_library()

        result = mixin.update_write_mode(library, "minimal")

        assert result == 4
        db.library.change_write_mode.assert_called_once_with(library, "minimal")


class TestDeleteLibrary:
    """Tests for ``LibraryAdminMixin.delete_library``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_deletes_library_without_watcher_service(self) -> None:
        """Delete should still delegate when no watcher service is configured."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()

        with patch(
            "nomarr.facades.library.admin.delete_library",
            return_value=True,
        ) as mock_delete_library:
            result = mixin.delete_library(library)

        assert result is True
        mock_delete_library.assert_called_once_with(db=mixin.db, library=library)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_does_not_stop_watcher_when_library_not_observed(self) -> None:
        """Watcher stop should be skipped when the library is not being observed."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.file_watcher_service = MagicMock()
        mixin.file_watcher_service.observers = {"Other Library": object()}
        library = _make_library()

        with patch(
            "nomarr.facades.library.admin.delete_library",
            return_value=False,
        ) as mock_delete_library:
            result = mixin.delete_library(library)

        assert result is False
        mixin.file_watcher_service.stop_watching_library.assert_not_called()
        mock_delete_library.assert_called_once_with(db=mixin.db, library=library)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_stops_watcher_before_deleting_observed_library(self) -> None:
        """Observed libraries should stop watching before persistence delete runs."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.file_watcher_service = MagicMock()
        mixin.file_watcher_service.observers = {"Rock Library": object()}
        library = _make_library()
        call_order: list[str] = []

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append("delete")
            return True

        def _stop_watching_library(library_name: str) -> None:
            call_order.append("stop")

        mixin.file_watcher_service.stop_watching_library.side_effect = _stop_watching_library

        with patch(
            "nomarr.facades.library.admin.delete_library",
            side_effect=_delete_library,
        ) as mock_delete_library:
            result = mixin.delete_library(library)

        assert result is True
        assert call_order == ["stop", "delete"]
        mixin.file_watcher_service.stop_watching_library.assert_called_once_with("Rock Library")
        mock_delete_library.assert_called_once_with(db=mixin.db, library=library)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_quiesces_scan_and_write_tasks_before_delete(self) -> None:
        """Delete should cancel+join the scan, write and format-conversion tasks before removing the library."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        mixin.background_tasks.cancel_and_join.return_value = True
        library = _make_library()

        with patch(
            "nomarr.facades.library.admin.delete_library",
            return_value=True,
        ) as mock_delete_library:
            result = mixin.delete_library(library)

        assert result is True
        scan_id = library_task_id(library, "scan")
        write_id = write_tags_task_id(library)
        convert_id = library_task_id(library, "format_convert")
        called_task_ids = [call.args[0] for call in mixin.background_tasks.cancel_and_join.call_args_list]
        assert called_task_ids == [scan_id, write_id, convert_id]
        mock_delete_library.assert_called_once_with(db=mixin.db, library=library)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_renamed_library_deletion_quiesces_uuid_tasks_before_persistence_delete(self) -> None:
        """A rename must not orphan UUID-owned tasks during deletion."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        original_library = _make_library()
        renamed_library = replace(original_library, name="Renamed Rock Library")
        call_order: list[tuple[str, str]] = []

        def _cancel_and_join(task_id: str, timeout: float | None = None) -> bool:
            call_order.append(("quiesce", task_id))
            return True

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append(("delete", library.name))
            return True

        mixin.background_tasks.cancel_and_join.side_effect = _cancel_and_join

        with patch(
            "nomarr.facades.library.admin.delete_library",
            side_effect=_delete_library,
        ):
            result = mixin.delete_library(renamed_library)

        assert result is True
        assert call_order == [
            ("quiesce", library_task_id(original_library, "scan")),
            ("quiesce", write_tags_task_id(original_library)),
            ("quiesce", library_task_id(original_library, "format_convert")),
            ("delete", "Renamed Rock Library"),
        ]

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rejects_deletion_when_scan_task_does_not_quiesce(self) -> None:
        """Delete should raise when the scan task refuses to stop."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        mixin.background_tasks.cancel_and_join.side_effect = [False, True]
        library = _make_library()

        with (
            patch("nomarr.facades.library.admin.delete_library") as mock_delete_library,
            pytest.raises(RuntimeError, match="scan task is still running"),
        ):
            mixin.delete_library(library)

        mock_delete_library.assert_not_called()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_rejects_deletion_when_write_task_does_not_quiesce(self) -> None:
        """Delete should raise when the write task refuses to stop."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        mixin.background_tasks.cancel_and_join.side_effect = [True, False]
        library = _make_library()

        with (
            patch("nomarr.facades.library.admin.delete_library") as mock_delete_library,
            pytest.raises(RuntimeError, match="tag-write task is still running"),
        ):
            mixin.delete_library(library)

        mock_delete_library.assert_not_called()

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_full_ordered_delete_stops_watcher_then_quiesces_then_deletes(self) -> None:
        """Delete must run watcher-stop → quiesce (scan, write, convert) → delete in order."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.file_watcher_service = MagicMock()
        mixin.file_watcher_service.observers = {"Rock Library": object()}
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        library = _make_library()
        call_order: list[str] = []

        def _stop_watching_library(library_name: str) -> None:
            call_order.append("stop")

        def _cancel_and_join(task_id: str, timeout: float | None = None) -> bool:
            call_order.append(f"quiesce:{task_id}")
            return True

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append("delete")
            return True

        mixin.file_watcher_service.stop_watching_library.side_effect = _stop_watching_library
        mixin.background_tasks.cancel_and_join.side_effect = _cancel_and_join

        with patch(
            "nomarr.facades.library.admin.delete_library",
            side_effect=_delete_library,
        ):
            result = mixin.delete_library(library)

        assert result is True
        scan_id = library_task_id(library, "scan")
        write_id = write_tags_task_id(library)
        convert_id = library_task_id(library, "format_convert")
        assert call_order == ["stop", f"quiesce:{scan_id}", f"quiesce:{write_id}", f"quiesce:{convert_id}", "delete"]

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_renamed_library_quiesces_stable_uuid_tasks_before_persistence_delete(self) -> None:
        """A renamed library must quiesce both stable-identity tasks before deletion."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.background_tasks = MagicMock()
        mixin.pipeline.bts = mixin.background_tasks
        original_library = _make_library()
        renamed_library = Library(
            name="Renamed Rock Library",
            root_path=original_library.root_path,
            library_uuid=original_library.library_uuid,
            is_enabled=original_library.is_enabled,
            watch_mode=original_library.watch_mode,
            file_write_mode=original_library.file_write_mode,
            library_auto_write=original_library.library_auto_write,
        )
        call_order: list[str] = []

        def _cancel_and_join(task_id: str, timeout: float | None = None) -> bool:
            call_order.append(f"quiesce:{task_id}")
            return True

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append("delete")
            return True

        mixin.background_tasks.cancel_and_join.side_effect = _cancel_and_join

        with patch(
            "nomarr.facades.library.admin.delete_library",
            side_effect=_delete_library,
        ) as mock_delete_library:
            result = mixin.delete_library(renamed_library)

        assert result is True
        assert renamed_library.library_uuid == original_library.library_uuid
        scan_id = library_task_id(renamed_library, "scan")
        write_id = write_tags_task_id(renamed_library)
        convert_id = library_task_id(renamed_library, "format_convert")
        assert call_order == [f"quiesce:{scan_id}", f"quiesce:{write_id}", f"quiesce:{convert_id}", "delete"]
        mock_delete_library.assert_called_once_with(db=mixin.db, library=renamed_library)


class TestBuildSongLocator:
    """Tests for ``LibraryAdminMixin.build_song_locator``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_raises_when_stored_library_uuid_is_none(self) -> None:
        """A library row with no persisted ``library_uuid`` cannot build a locator."""
        mock_db = MagicMock()
        library = Library(name="Rock Library", root_path="/music/rock", library_uuid=None)
        mock_db.library.get_library_by_uuid.return_value = library
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())

        with pytest.raises(ValueError, match="has no persisted library_uuid"):
            mixin.build_song_locator("c0ffee00-0000-4000-8000-000000000000", "album/track.flac")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_raises_when_library_uuid_unknown(self) -> None:
        """An unknown ``library_uuid`` is a lookup miss, not a locator."""
        mock_db = MagicMock()
        mock_db.library.get_library_by_uuid.return_value = None
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())

        with pytest.raises(ValueError, match="Unknown library_uuid"):
            mixin.build_song_locator("c0ffee00-0000-4000-8000-000000000000", "album/track.flac")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_raises_when_song_path_unknown(self) -> None:
        """A path with no persisted song cannot produce a locator."""
        mock_db = MagicMock()
        mock_db.library.get_library_by_uuid.return_value = Library(
            name="Rock Library",
            root_path="/music/rock",
            library_uuid="c0ffee00-0000-4000-8000-000000000000",
        )
        mock_db.library.get_song.return_value = None
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())

        with pytest.raises(ValueError, match="Unknown song path"):
            mixin.build_song_locator("c0ffee00-0000-4000-8000-000000000000", "album/missing.flac")

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_uuid_bearing_locator_for_known_song(self) -> None:
        """A known library + song path returns the complete UUID-bearing locator."""
        mock_db = MagicMock()
        library = Library(
            name="Rock Library",
            root_path="/music/rock",
            library_uuid="c0ffee00-0000-4000-8000-000000000000",
        )
        mock_db.library.get_library_by_uuid.return_value = library
        mock_db.library.get_song.return_value = MagicMock()
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())

        result = mixin.build_song_locator("c0ffee00-0000-4000-8000-000000000000", "album/track.flac")

        assert result == SongIdentity(
            library=LibraryIdentity(
                library_uuid="c0ffee00-0000-4000-8000-000000000000",
                name="Rock Library",
                root_path="/music/rock",
            ),
            normalized_path="album/track.flac",
        )
        mock_db.library.get_song.assert_called_once_with(result)


class TestClearLibraryData:
    """Tests for ``LibraryAdminMixin.clear_library_data``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_clear_library_data_passes_configured_root_to_component(self) -> None:
        """clear_library_data must forward the configured library_root to the admin component."""
        mock_db = MagicMock()
        mock_cfg = MagicMock()
        mock_cfg.library_root = "/configured-music"
        mixin = _ConcreteAdminMixin(mock_db, mock_cfg)

        with patch(
            "nomarr.facades.library.admin.clear_library_data",
        ) as mock_clear_component:
            mixin.clear_library_data()

        mock_clear_component.assert_called_once_with(db=mock_db, library_root="/configured-music")
