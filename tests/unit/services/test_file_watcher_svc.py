"""Unit tests for FileWatcherService.

Tests verify:
- File event filtering (audio files only, ignore temp/hidden)
- Thread-safe event handling
- Watch lifecycle (start/stop)
- Per-library watch modes (event/poll/off)
"""

import errno
import threading
import time
from dataclasses import replace
from unittest.mock import MagicMock, patch

import pytest
from watchdog.observers import Observer

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.exceptions import FilesystemError
from nomarr.helpers.fs_contract import fact_from_error
from nomarr.helpers.time_helper import internal_s
from nomarr.services import file_watcher_svc as file_watcher_svc_module
from nomarr.services.file_watcher_svc import (
    FileWatcherService,
    LibraryEventHandler,
)


def _library_name(value) -> str:
    """Normalise a library key (natural name or Library) to its name."""
    return value.name if hasattr(value, "name") else value


def _mock_get_library_watch_config(mock_db, library):
    """Return the watch projection for a domain library from the mock database."""
    resolved = mock_db.library.get_library(library)
    if resolved is None:
        return None
    return {
        "root_path": resolved.root_path,
        "watch_mode": resolved.watch_mode,
        "is_enabled": resolved.is_enabled,
    }


@pytest.fixture
def temp_library(tmp_path):
    """Create temporary library directory with structure."""
    library_root = tmp_path / "music"
    library_root.mkdir()

    # Create folder structure
    (library_root / "Rock").mkdir()
    (library_root / "Rock" / "Beatles").mkdir()
    (library_root / "Jazz").mkdir()

    return library_root


@pytest.fixture
def mock_db(temp_library):
    """Mock Database with one library."""

    class MockDB:
        class LibrariesOps:
            def __init__(self, library_root):
                self.library_root = library_root
                self.libraries = {}  # Store library documents keyed by name

            def get_library(self, library_id):
                name = _library_name(library_id)
                # Return stored library if exists, else default
                if name in self.libraries:
                    return self.libraries[name]

                return Library(
                    name=name,
                    root_path=str(self.library_root),
                    is_enabled=True,
                    watch_mode="off",
                )

            def get_library_by_name(self, name):
                if name in self.libraries:
                    return self.libraries[name]
                if name in ("Test Library", "Test Library 2"):
                    return Library(name=name, root_path=str(self.library_root))
                return None

            def update_library(self, library_id, **kwargs):
                """Update library document (mock implementation)."""
                name = _library_name(library_id)
                if name not in self.libraries:
                    # Initialize if doesn't exist
                    self.libraries[name] = self.get_library(name)

                self.libraries[name] = replace(self.libraries[name], **kwargs)

        def __init__(self):
            self.library = self.LibrariesOps(temp_library)

    return MockDB()


@pytest.fixture
def mock_library_service(temp_library):
    """Mock LibraryFacade that records scan calls."""

    class MockLibraryService:
        def __init__(self, temp_library):
            self.scan_calls = []
            self._libraries = {
                "Test Library": Library(name="Test Library", root_path=str(temp_library)),
                "Test Library 2": Library(name="Test Library 2", root_path=str(temp_library)),
            }

        def get_library_by_name(self, name):
            return self._libraries.get(name)

        def start_quick_scan(self, library) -> dict[str, str]:
            self.scan_calls.append({"library_id": library.name, "scan_type": "quick"})
            return {"status": "ok"}

        def start_scan(self, library) -> dict[str, str]:
            return self.start_quick_scan(library)

    return MockLibraryService(temp_library)


class TestLibraryEventHandler:
    """Test file event filtering."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_filters_audio_files(self, temp_library):
        """Handler should accept audio files."""
        received_events = []

        def callback(library_id, relative_path):
            received_events.append((library_id, relative_path))

        handler = LibraryEventHandler(
            library_id="libraries/lib1",
            library_root=temp_library,
            callback=callback,
        )

        # Create audio file
        audio_file = temp_library / "Rock" / "song.mp3"
        audio_file.touch()

        # Simulate file event
        from watchdog.events import FileModifiedEvent

        event = FileModifiedEvent(str(audio_file))
        handler.on_any_event(event)

        # Should receive event (normalize path for cross-platform)
        assert len(received_events) == 1
        assert received_events[0][0] == "libraries/lib1"
        # Path may use OS separators, normalize to forward slashes for comparison
        received_path = received_events[0][1].replace("\\", "/")
        assert received_path == "Rock/song.mp3"

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_ignores_non_audio_files(self, temp_library):
        """Handler should ignore non-audio files."""
        received_events = []

        def callback(library_id, relative_path):
            received_events.append((library_id, relative_path))

        handler = LibraryEventHandler(
            library_id="libraries/lib1",
            library_root=temp_library,
            callback=callback,
        )

        # Create non-audio file
        text_file = temp_library / "Rock" / "notes.txt"
        text_file.touch()

        # Simulate file event
        from watchdog.events import FileModifiedEvent

        event = FileModifiedEvent(str(text_file))
        handler.on_any_event(event)

        # Should NOT receive event
        assert len(received_events) == 0

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_ignores_temp_files(self, temp_library):
        """Handler should ignore temporary files."""
        received_events = []

        def callback(library_id, relative_path):
            received_events.append((library_id, relative_path))

        handler = LibraryEventHandler(
            library_id="libraries/lib1",
            library_root=temp_library,
            callback=callback,
        )

        # Create temp file (audio extension but temp naming)
        temp_file = temp_library / "Rock" / ".song.mp3"
        temp_file.touch()

        # Simulate file event
        from watchdog.events import FileModifiedEvent

        event = FileModifiedEvent(str(temp_file))
        handler.on_any_event(event)

        # Should NOT receive event
        assert len(received_events) == 0

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_ignores_directory_events(self, temp_library):
        """Handler should ignore directory events."""
        received_events = []

        def callback(library_id, relative_path):
            received_events.append((library_id, relative_path))

        handler = LibraryEventHandler(
            library_id="libraries/lib1",
            library_root=temp_library,
            callback=callback,
        )

        # Simulate directory event
        from watchdog.events import DirModifiedEvent

        event = DirModifiedEvent(str(temp_library / "Rock"))
        handler.on_any_event(event)

        # Should NOT receive event
        assert len(received_events) == 0


class TestRelevantFiles:
    """The watcher reacts to the music a scan would read, and to playlists and covers."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.parametrize(
        ("name", "relevant"),
        [("a.opus", True), ("a.mp4", True), ("a.m3u", True), ("cover.jpg", True), ("a.wav", False), ("a.aac", False)],
    )
    @pytest.mark.proves("event-mode changes are filtered to supported audio, playlist, and image files")
    def test_reacts_to_the_same_music_files_as_a_scan(self, temp_library, name: str, relevant: bool) -> None:
        handler = LibraryEventHandler("Test Library", temp_library, lambda *_: None)
        assert handler._is_relevant_file(temp_library / name) is relevant


class TestThreadSafety:
    """Test thread-safe event handling."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_handles_concurrent_events(self, mock_db, mock_library_service):
        """Should handle events from multiple threads safely."""
        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            debounce_seconds=0.1,
        )

        # Simulate events from multiple "threads" (synchronously for testing)
        for i in range(10):
            watcher._on_file_change("Test Library", f"Rock/song{i}.mp3")

        # Wait for debounce
        time.sleep(0.2)

        # Should have batched all events into a single scan call
        assert len(mock_library_service.scan_calls) == 1
        assert mock_library_service.scan_calls[0]["library_id"] == "Test Library"
        assert mock_library_service.scan_calls[0]["scan_type"] == "quick"


class TestWatcherLifecycle:
    """Test watcher start/stop lifecycle."""

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    def test_stop_all_watchers(self, mock_db, mock_library_service, temp_library):
        """Should stop all watchers."""
        # Set watch_mode to 'event' so watcher starts
        mock_db.library.update_library("Test Library", watch_mode="event")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            debounce_seconds=0.1,
        )

        # Start multiple watchers (same library for testing)
        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

        watcher.stop_all()

        # Should have no observers
        assert len(watcher.observers) == 0


class TestPerLibraryWatchMode:
    """Test per-library watch mode configuration (off, event, poll)."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_watch_mode_off_no_watcher_started(self, mock_db, mock_library_service):
        """Libraries with watch_mode='off' should not start watcher."""
        # Set library watch_mode to 'off'
        mock_db.library.update_library("Test Library", watch_mode="off")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
        )

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

        # No observer/task should be created
        assert "Test Library" not in watcher.observers

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_watch_mode_event_starts_observer(self, mock_db, mock_library_service, temp_library):
        """Libraries with watch_mode='event' should start watchdog Observer."""
        # Set library watch_mode to 'event'
        mock_db.library.update_library("Test Library", watch_mode="event")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
        )

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

        # Observer should be created (not a threading.Thread)
        assert "Test Library" in watcher.observers
        assert isinstance(watcher.observers["Test Library"], Observer)

        # Cleanup
        watcher.stop_watching_library("Test Library")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_watch_mode_poll_starts_task(self, mock_db, mock_library_service):
        """Libraries with watch_mode='poll' should start polling task."""
        # Set library watch_mode to 'poll'
        mock_db.library.update_library("Test Library", watch_mode="poll")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=0.1,  # Short interval for testing
        )

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

        # Polling task should be created
        assert "Test Library" in watcher.observers
        assert isinstance(watcher.observers["Test Library"], threading.Thread)

        # Cleanup
        watcher.stop_watching_library("Test Library")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_switch_watch_mode_off_to_event(self, mock_db, mock_library_service, temp_library):
        """switch_watch_mode should transition from 'off' to 'event'."""
        # Start with watch_mode='off'
        mock_db.library.update_library("Test Library", watch_mode="off")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
        )

        # Verify no watcher initially
        with (
            patch(
                "nomarr.services.file_watcher_svc.get_library_watch_config",
                side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
            ),
            patch(
                "nomarr.services.file_watcher_svc.UpdateLibraryMetadataComp",
            ) as update_library_metadata_comp,
        ):
            update_library_metadata_comp.return_value.update = MagicMock(side_effect=mock_db.library.update_library)
            watcher.start_watching_library("Test Library")
            assert "Test Library" not in watcher.observers

            # Switch to 'event'
            watcher.switch_watch_mode("Test Library", "event")

        # Observer should be created
        assert "Test Library" in watcher.observers
        assert isinstance(watcher.observers["Test Library"], Observer)

        # Verify database was updated
        library = mock_db.library.get_library("Test Library")
        assert library.watch_mode == "event"

        # Cleanup
        watcher.stop_watching_library("Test Library")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_switch_watch_mode_event_to_poll(self, mock_db, mock_library_service, temp_library):
        """switch_watch_mode should transition from 'event' to 'poll'."""
        # Start with watch_mode='event'
        mock_db.library.update_library("Test Library", watch_mode="event")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=0.1,
        )

        with (
            patch(
                "nomarr.services.file_watcher_svc.get_library_watch_config",
                side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
            ),
            patch(
                "nomarr.services.file_watcher_svc.UpdateLibraryMetadataComp",
            ) as update_library_metadata_comp,
        ):
            update_library_metadata_comp.return_value.update = MagicMock(side_effect=mock_db.library.update_library)
            watcher.start_watching_library("Test Library")

            # Verify observer exists
            assert "Test Library" in watcher.observers
            assert isinstance(watcher.observers["Test Library"], Observer)

            # Switch to 'poll'
            watcher.switch_watch_mode("Test Library", "poll")

        # Should now be a polling task
        assert "Test Library" in watcher.observers
        assert isinstance(watcher.observers["Test Library"], threading.Thread)

        # Verify database was updated
        library = mock_db.library.get_library("Test Library")
        assert library.watch_mode == "poll"

        # Cleanup
        watcher.stop_watching_library("Test Library")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_switch_watch_mode_poll_to_off(self, mock_db, mock_library_service):
        """switch_watch_mode should transition from 'poll' to 'off'."""
        # Start with watch_mode='poll'
        mock_db.library.update_library("Test Library", watch_mode="poll")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=0.1,
        )

        with (
            patch(
                "nomarr.services.file_watcher_svc.get_library_watch_config",
                side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
            ),
            patch(
                "nomarr.services.file_watcher_svc.UpdateLibraryMetadataComp",
            ) as update_library_metadata_comp,
        ):
            update_library_metadata_comp.return_value.update = MagicMock(side_effect=mock_db.library.update_library)
            watcher.start_watching_library("Test Library")

            # Verify polling task exists
            assert "Test Library" in watcher.observers
            assert isinstance(watcher.observers["Test Library"], threading.Thread)

            # Switch to 'off'
            watcher.switch_watch_mode("Test Library", "off")

        # Should no longer have watcher
        assert "Test Library" not in watcher.observers

        # Verify database was updated
        library = mock_db.library.get_library("Test Library")
        assert library.watch_mode == "off"

    @pytest.mark.spec("20261221-061019-library-automation-settings-have-explicit-watch-and-file-write-modes")
    def test_switch_watch_mode_invalid_mode_raises(self, mock_db, mock_library_service):
        """switch_watch_mode should raise ValueError for invalid modes."""
        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
        )

        with pytest.raises(ValueError, match="Invalid watch_mode"):
            watcher.switch_watch_mode(1, "invalid")

        with pytest.raises(ValueError, match="Invalid watch_mode"):
            watcher.switch_watch_mode(1, "")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_polling_triggers_periodic_scans(self, mock_db, mock_library_service):
        """Polling mode should trigger full-library scans at intervals."""
        # Set library watch_mode to 'poll'
        mock_db.library.update_library("Test Library", watch_mode="poll")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=0.1,  # Short interval for testing
        )

        # Start watching
        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

            # Verify polling task was created
            assert "Test Library" in watcher.observers
            assert isinstance(watcher.observers["Test Library"], threading.Thread)

            # Wait for 2-3 poll cycles
            time.sleep(0.35)

        # Stop watching (cancels task)
        watcher.stop_watching_library("Test Library")

        # Should have triggered 2-3 scans
        assert len(mock_library_service.scan_calls) >= 2
        assert len(mock_library_service.scan_calls) <= 3

        # Each call should be a quick scan for the correct library
        for call in mock_library_service.scan_calls:
            assert call["library_id"] == "Test Library"
            assert call["scan_type"] == "quick"

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_polling_stop_cancels_task(self, mock_db, mock_library_service):
        """Stopping polling mode should cancel the polling task."""
        mock_db.library.update_library("Test Library", watch_mode="poll")

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=1.0,
        )

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")

            # Get thread
            thread = watcher.observers["Test Library"]
            assert isinstance(thread, threading.Thread)
            assert thread.is_alive()

        # Stop watching
        watcher.stop_watching_library("Test Library")

        # Give thread a moment to finish
        time.sleep(0.05)

        # Thread should no longer be alive
        assert not thread.is_alive()

        # Should no longer be in observers
        assert "Test Library" not in watcher.observers

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    def test_stop_all_handles_mixed_modes(self, mock_db, mock_library_service, temp_library):
        """stop_all() should handle both event and polling modes gracefully."""
        # Create library with event mode
        mock_db.library.update_library("Test Library", watch_mode="event")

        # Create library with poll mode
        mock_db.library.libraries["Test Library 2"] = Library(
            name="Test Library 2",
            root_path=str(temp_library),
            is_enabled=True,
            watch_mode="poll",
        )

        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=1.0,
        )

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=lambda _db, library: _mock_get_library_watch_config(mock_db, library),
        ):
            watcher.start_watching_library("Test Library")
            watcher.start_watching_library("Test Library 2")

        # Verify both exist
        assert "Test Library" in watcher.observers
        assert "Test Library 2" in watcher.observers

        # Stop all
        watcher.stop_all()

        # Should be empty
        assert len(watcher.observers) == 0


class TestSyncWatchers:
    """Tests for FileWatcherService.sync_watchers."""

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    def test_polling_loop_exits_when_watch_mode_becomes_off(self, mock_db, mock_library_service):
        """_polling_loop should stop when watch_mode flips to off mid-poll."""
        mock_db.library.update_library("Test Library", watch_mode="poll")
        watcher = FileWatcherService(
            db=mock_db,
            pipeline=mock_library_service,
            polling_interval_seconds=0.1,
        )
        get_call_count = [0]

        def _get_config(_db, library):
            get_call_count[0] += 1
            lib = _mock_get_library_watch_config(mock_db, library)
            if get_call_count[0] > 1:
                return {**lib, "watch_mode": "off"}
            return lib

        with patch(
            "nomarr.services.file_watcher_svc.get_library_watch_config",
            side_effect=_get_config,
        ):
            watcher.start_watching_library("Test Library")
            thread = watcher.observers["Test Library"]
            time.sleep(0.25)
        assert not thread.is_alive()
        assert "Test Library" not in watcher.observers
        assert "Test Library" not in watcher._stop_events
        assert "Test Library" not in watcher.last_poll_time


class TestRootPresenceContract:
    """Part-B §8.8: root presence is a classified fact, not a boolean preflight."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_start_watching_library_missing_root_raises_filesystem_error_with_fact(self, tmp_path, monkeypatch) -> None:
        """A genuinely missing root raises ``FilesystemError`` with a classified fact."""
        library = Library(name="Missing", root_path=str(tmp_path / "not_there"), is_enabled=True)
        library_service = MagicMock()
        library_service.get_library_by_name.return_value = library
        config = {"root_path": library.root_path, "watch_mode": "event", "is_enabled": True}
        monkeypatch.setattr(file_watcher_svc_module, "get_library_watch_config", lambda _db, _lib: config)
        watcher = FileWatcherService(db=MagicMock(), pipeline=library_service)

        with pytest.raises(ValueError) as exc_info:
            watcher.start_watching_library("Missing")

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.presence == "unknown"
        assert error.fact.kind == "unconfirmed_missing"

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_start_watching_library_transient_root_oserror_is_not_a_missing_root(self, tmp_path, monkeypatch) -> None:
        """A transient NAS error is ``storage_unavailable``, not a permanent missing root."""
        library = Library(name="Stale", root_path=str(tmp_path), is_enabled=True)
        library_service = MagicMock()
        library_service.get_library_by_name.return_value = library
        config = {"root_path": library.root_path, "watch_mode": "off", "is_enabled": True}
        monkeypatch.setattr(file_watcher_svc_module, "get_library_watch_config", lambda _db, _lib: config)
        stale = fact_from_error(OSError(errno.ESTALE, "Stale file handle"), path=library.root_path)
        monkeypatch.setattr(file_watcher_svc_module, "probe_fact", lambda _path: stale, raising=False)
        monkeypatch.setattr("nomarr.helpers.fs_contract.probe_fact", lambda _path: stale, raising=False)
        watcher = FileWatcherService(db=MagicMock(), pipeline=library_service)

        with pytest.raises(ValueError) as exc_info:
            watcher.start_watching_library("Stale")

        error = exc_info.value
        assert isinstance(error, FilesystemError)
        assert error.fact.kind == "storage_unavailable"
        assert error.fact.kind != "unconfirmed_missing"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


@pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
@pytest.mark.unit
class TestWatcherSelfRepair:
    """A watcher that could not start, or died, is brought back without a settings change."""

    @staticmethod
    def _service(monkeypatch: pytest.MonkeyPatch) -> FileWatcherService:
        monkeypatch.setattr(file_watcher_svc_module, "WATCHER_RESYNC_SECONDS", 0.1)
        return FileWatcherService(
            db=MagicMock(), pipeline=MagicMock(), debounce_seconds=0.05, polling_interval_seconds=0.05
        )

    @pytest.mark.spec("20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not")
    @pytest.mark.proves("A watcher that never started or that died is started again at the next periodic check")
    def test_a_root_that_was_not_mounted_at_startup_is_watched_once_it_appears(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        service = self._service(monkeypatch)
        unmounted = FilesystemError(
            "Library path is not accessible", fact=fact_from_error(FileNotFoundError(errno.ENOENT, "x"), path="/music")
        )
        starts: list[str] = []

        def start(library_id: str) -> None:
            starts.append(library_id)
            if len(starts) == 1:
                raise unmounted
            service.observers[library_id] = MagicMock()
            service.observers[library_id].is_alive.return_value = True
            service.observers[library_id].emitters = ()
            service._watching[library_id] = ("event", "/music")

        service.start_watching_library = start  # type: ignore[method-assign]
        try:
            with patch.object(
                file_watcher_svc_module,
                "list_watchable_libraries",
                return_value=[{"id": "Main", "watch_mode": "event", "root_path": "/music"}],
            ):
                service.sync_watchers()
                assert "Main" not in service.observers
                deadline = internal_s().value + 5
                while "Main" not in service.observers and internal_s().value < deadline:
                    time.sleep(0.02)
                assert "Main" in service.observers
        finally:
            service.stop_all()

    @pytest.mark.spec("20261223-194624-a-library-watcher-retries-a-refused-scan-and-is-restarted-when-it-is-not")
    @pytest.mark.proves("A watcher that never started or that died is started again at the next periodic check")
    def test_a_watcher_that_died_is_replaced(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service = self._service(monkeypatch)
        dead = MagicMock()
        dead.is_alive.return_value = False
        service.observers["Main"] = dead
        service._watching["Main"] = ("event", "/music")
        service.start_watching_library = MagicMock()  # type: ignore[method-assign]
        try:
            with patch.object(
                file_watcher_svc_module,
                "list_watchable_libraries",
                return_value=[{"id": "Main", "watch_mode": "event", "root_path": "/music"}],
            ):
                service.sync_watchers()
        finally:
            service.stop_all()

        dead.stop.assert_called_once()
        service.start_watching_library.assert_called_once_with("Main")

    @pytest.mark.spec("20261221-061056-configured-library-watchers-trigger-bounded-scans-without-tagging")
    @pytest.mark.proves("switching a library to off must stop its watcher and clear its pending changes.")
    def test_stop_all_stops_the_resync(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A clear or delete stops every watcher; none may be restarted behind its back."""
        service = self._service(monkeypatch)
        service.start_watching_library = MagicMock()  # type: ignore[method-assign]
        with patch.object(
            file_watcher_svc_module,
            "list_watchable_libraries",
            return_value=[{"id": "Main", "watch_mode": "event", "root_path": "/music"}],
        ) as listing:
            service.sync_watchers()
            service.stop_all()
            calls = listing.call_count
            time.sleep(0.4)

        assert listing.call_count == calls

    @pytest.mark.proves("Poll mode periodically requests a quick library scan")
    def test_a_poll_loop_survives_a_database_error(self) -> None:
        service = FileWatcherService(db=MagicMock(), pipeline=MagicMock(), polling_interval_seconds=0.05)
        library = MagicMock()
        service._db.library.get_library_by_name.side_effect = [RuntimeError("database restarting"), library, library]
        service._stop_events["Main"] = threading.Event()
        with patch.object(
            file_watcher_svc_module,
            "get_library_watch_config",
            return_value={"watch_mode": "poll", "is_enabled": True, "root_path": "/music"},
        ):
            thread = threading.Thread(target=service._polling_loop, args=("Main",), daemon=True)
            thread.start()
            deadline = internal_s().value + 5
            while service._pipeline.start_scan.call_count == 0 and internal_s().value < deadline:
                time.sleep(0.02)
            service._stop_events["Main"].set()
            thread.join(timeout=5)

        assert service._pipeline.start_scan.call_count >= 1
