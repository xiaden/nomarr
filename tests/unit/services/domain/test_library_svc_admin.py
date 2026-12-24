"""Tests for ``nomarr.facades.library.admin``."""

from __future__ import annotations

from dataclasses import replace
from typing import Literal
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.library.admin import LibraryAdminMixin, LibraryDataServices
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryPipelineState
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import DuplicateEntityError, LibraryOperationConflict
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
        self.data_services = LibraryDataServices()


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

    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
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


class TestUpdateLibrary:
    """Tests for ``LibraryAdminMixin.update_library``."""

    @pytest.mark.spec("20261222-034755-a-library-name-is-unique")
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

    @pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.parametrize(
        ("state", "changes"),
        [
            (LibraryPipelineState(scan_state="scanning"), {"root_path": "new"}),
            (LibraryPipelineState(tag_write_state="writing"), {"root_path": "new"}),
            (LibraryPipelineState(tag_write_state="writing"), {"name": "Renamed", "file_write_mode": "none"}),
        ],
    )
    @pytest.mark.proves("a conflicting request is answered with a conflict and the current detail")
    def test_a_refused_update_changes_nothing(self, state: LibraryPipelineState, changes: dict[str, str]) -> None:
        """Root and write-mode changes wait for running work; the name is not applied first."""
        mock_db = MagicMock()
        mock_db.library.get_pipeline_state.return_value = state
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())
        library = _make_library()

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library),
            patch("nomarr.facades.library.admin.resolve_library_root") as resolve_root,
            patch("nomarr.facades.library.admin.update_library_record") as update_record,
            patch.object(mixin, "update_library_metadata") as update_metadata,
            pytest.raises(LibraryOperationConflict),
        ):
            mixin.update_library(library, **changes)

        resolve_root.assert_not_called()
        update_record.assert_not_called()
        update_metadata.assert_not_called()
        mock_db.library.change_write_mode.assert_not_called()

    @pytest.mark.spec("20261223-194624-a-library-name-holds-no-slash-and-no-percent-sign")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.parametrize("name", ["", "   ", "Rock/Pop", "100% Live"])
    @pytest.mark.proves("Creating or renaming a library to a name with / or % is refused")
    def test_a_name_no_url_can_carry_is_refused(self, name: str) -> None:
        """Such a library could not be addressed by any route afterwards."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library),
            patch("nomarr.facades.library.admin.UpdateLibraryMetadataComp") as comp,
            pytest.raises(ValueError, match="must not"),
        ):
            mixin.update_library(library, name=name)

        comp.assert_not_called()

    @pytest.mark.spec("20261224-111040-moving-a-library-folder-makes-the-next-quick-scan-check-everything")
    @pytest.mark.proves("Changing the root folder of a library makes its next quick scan check every folder again.")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_a_moved_root_drops_the_folder_cache_so_the_next_quick_scan_rebases_every_song(self) -> None:
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        library = _make_library()

        with (
            patch.object(mixin, "_get_library_or_error", return_value=library),
            patch("nomarr.facades.library.admin.resolve_library_root", side_effect=lambda _db, _base, _lib, root: root),
            patch("nomarr.facades.library.admin.update_library_record"),
            patch("nomarr.facades.library.admin.cleanup_stale_folders") as cleanup,
        ):
            mixin.update_library(library, root_path="/mnt/nas/rock")
            cleanup.assert_called_once_with(mixin.db, library, set())

            cleanup.reset_mock()
            mixin.update_library(library, root_path="/music/rock")  # the same root: cache stays
            cleanup.assert_not_called()


class TestDeleteLibrary:
    """Tests for ``LibraryAdminMixin.delete_library``."""

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_stops_watcher_before_deleting_observed_library(self) -> None:
        """File watching stops before the persistence delete runs, and starts again after it."""
        mixin = _ConcreteAdminMixin(MagicMock(), MagicMock())
        mixin.file_watcher_service = MagicMock()
        mixin.file_watcher_service.observers = {"Rock Library": object()}
        library = _make_library()
        call_order: list[str] = []

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append("delete")
            return True

        def _stop_watching() -> None:
            call_order.append("stop")

        mixin.file_watcher_service.stop_all.side_effect = _stop_watching

        with patch(
            "nomarr.facades.library.admin.delete_library",
            side_effect=_delete_library,
        ) as mock_delete_library:
            result = mixin.delete_library(library)

        assert result is True
        assert call_order == ["stop", "delete"]
        mixin.file_watcher_service.stop_all.assert_called_once_with()
        mock_delete_library.assert_called_once_with(db=mixin.db, library=library)

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

        def _stop_watching() -> None:
            call_order.append("stop")

        def _cancel_and_join(task_id: str, timeout: float | None = None) -> bool:
            call_order.append(f"quiesce:{task_id}")
            return True

        def _delete_library(*, db: MagicMock, library: Library) -> bool:
            call_order.append("delete")
            return True

        mixin.file_watcher_service.stop_all.side_effect = _stop_watching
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

    @pytest.mark.spec("20261221-073410-deleting-a-library-first-stops-its-watcher-and-quiesces-its-tasks-and-is")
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

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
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

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_raises_when_library_uuid_unknown(self) -> None:
        """An unknown ``library_uuid`` is a lookup miss, not a locator."""
        mock_db = MagicMock()
        mock_db.library.get_library_by_uuid.return_value = None
        mixin = _ConcreteAdminMixin(mock_db, MagicMock())

        with pytest.raises(ValueError, match="Unknown library_uuid"):
            mixin.build_song_locator("c0ffee00-0000-4000-8000-000000000000", "album/track.flac")

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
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

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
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


class TestOverlappingDestructiveMaintenance:
    """A second clear or delete must not restart workers in the middle of the first."""

    @pytest.mark.spec("20261222-034755-a-library-runs-one-lifecycle-operation-at-a-time-scan-hydration-tag-writ")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("a conflicting request is answered with a conflict and the current detail")
    def test_a_clear_during_a_delete_is_refused_and_leaves_the_delete_running(self) -> None:
        first = _ConcreteAdminMixin(MagicMock(), MagicMock())
        first.file_watcher_service = MagicMock()
        second = _ConcreteAdminMixin(MagicMock(), MagicMock())
        second.cfg.library_root = "/music"
        second.file_watcher_service = MagicMock()
        library = _make_library()
        refused: list[Exception] = []

        def _delete_while_second_asks(*, db: MagicMock, library: Library) -> bool:
            try:
                second.clear_library_data()
            except RuntimeError as error:
                refused.append(error)
            return True

        with patch("nomarr.facades.library.admin.delete_library", side_effect=_delete_while_second_asks):
            first.delete_library(library)

        assert len(refused) == 1
        second.file_watcher_service.stop_all.assert_not_called()  # it touched nothing
        # And the lock is free again afterwards.
        with patch("nomarr.facades.library.admin.clear_library_data"):
            second.clear_library_data()
