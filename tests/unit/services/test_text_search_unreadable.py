"""The backfill remembers unreadable songs by path, fails when its process reports the library unavailable, pauses for a clear, and is reset by it."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from vibe_backfill_fakes import Children, FakeChild, work_through

from nomarr.components.ml.text_search.ml_vibe_text_comp import VibeModelFiles
from nomarr.facades.text_search import TextSearchFacade, TextSearchUnavailableError
from nomarr.helpers.constants.text_search import VIBE_UNREADABLE_RETRY_SECONDS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed
from nomarr.services.text_search_svc import TextSearchService
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
FILES = VibeModelFiles(audio="a", text="t", tokenizer="k", config="c", tag="vibe:t")  # type: ignore[arg-type]


def _item(n: int) -> SongToEmbed:
    return SongToEmbed(song=SongIdentity(library=LIB, normalized_path=f"{n}.flac"), path=f"/m/{n}.flac")


class _Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


def _service(songs: list[SongToEmbed]) -> tuple[TextSearchService, MagicMock, MagicMock, _Clock]:
    db, bts, clock = MagicMock(), MagicMock(), _Clock()
    pending = list(songs)
    unreadable: set[str] = set()
    db.ml.count_songs_missing_vector.side_effect = lambda *_: len(pending)
    db.ml.count_songs_missing_vector_among.side_effect = lambda _b, _t, paths: len(
        [p for p in pending if p.path in paths]
    )
    db.app.get_text_search_mode.return_value = "on"  # a person pressed Build before the restart
    children = Children(work_through(pending, unreadable))
    service = TextSearchService(db, bts, lambda: "models", clock, child_factory=children)
    service._load_mode()
    service._pending = pending  # type: ignore[attr-defined]
    service._unreadable_in_files = unreadable  # type: ignore[attr-defined]
    return service, db, bts, clock


def _run(
    service: TextSearchService,
    *,
    unreadable: set[str] = frozenset(),  # type: ignore[assignment]
) -> None:
    """One run: the backfill process finds the songs at *unreadable* unreadable."""
    service._unreadable_in_files.update(unreadable)  # type: ignore[attr-defined]
    with patch.object(TextSearchService, "files", return_value=FILES):
        service._backfill.running = True
        service._run_backfill()


def _status(service: TextSearchService, db: MagicMock) -> dict:
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=1, hot_count=0)
    with patch.object(TextSearchService, "files", return_value=FILES):
        return service.status()


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_unreadable_songs_are_counted_by_path_and_only_while_still_missing() -> None:
    """Counts stay right when an unreadable song is repaired or deleted and new songs arrive."""
    service, db, bts, _ = _service([_item(n) for n in range(4)])
    _run(service, unreadable={"/m/0.flac", "/m/1.flac"})
    status = _status(service, db)
    assert (status["missing"], status["unreadable"]) == (0, 2)
    pending = service._pending  # type: ignore[attr-defined]
    pending[:] = [p for p in pending if p.path != "/m/0.flac"] + [_item(8), _item(9), _item(10)]  # one deleted, 3 new
    status = _status(service, db)
    assert (status["missing"], status["unreadable"]) == (3, 1)
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.status(nudge=True)
    assert bts.start_task.call_count == 1  # new songs start a run although fewer than the unreadable count before


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_unreadable_songs_are_tried_again_after_a_day_and_by_build() -> None:
    """After the retry time the songs count as missing again; a Build forgets them at once."""
    service, db, _, clock = _service([_item(0), _item(1)])
    _run(service, unreadable={"/m/1.flac"})
    assert _status(service, db)["unreadable"] == 1
    clock.now += VIBE_UNREADABLE_RETRY_SECONDS
    status = _status(service, db)
    assert (status["missing"], status["unreadable"]) == (1, 0)
    service._unreadable["/m/1.flac"] = clock.now
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.start_backfill()
    assert service._unreadable == {}


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_run_whose_library_goes_away_fails_through_the_retry_policy_and_remembers_nothing() -> None:
    """The mount drops after a song was made: the process ends with the library's message, the run fails and waits.

    The song it reported unreadable earlier in the run (while the folder was there) is not remembered either:
    a failed run remembers nothing, so every song is tried again after the retry.
    """
    service, _, _, _ = _service([_item(i) for i in range(4)])
    message = "The music library is not available; check that its folder is there and mounted."

    def script(child: FakeChild) -> None:
        child.send(SongDone(VibeOutcome.MADE, "/m/0.flac"))
        child.send(SongDone(VibeOutcome.UNREADABLE, "/m/1.flac"))
        child.send(Final(FinalKind.FAILED, message))

    service._child_factory = Children(script)  # type: ignore[assignment]
    _run(service)
    assert service._retry.failures == 1
    assert service._backfill.error == message
    assert service._backfill.done == 1
    assert service._unreadable == {}
    assert service._retry.allowed() is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_many_corrupt_songs_in_an_available_library_are_remembered_not_a_failure() -> None:
    """Seven permanently corrupt songs, library folder fine: no failure however many, so they never end in giving up."""
    service, db, _, _ = _service([_item(i) for i in range(7)])
    _run(service, unreadable={f"/m/{i}.flac" for i in range(7)})
    assert service._retry.failures == 0
    assert service._backfill.error is None
    status = _status(service, db)
    assert (status["missing"], status["unreadable"]) == (0, 7)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_library_folder_is_unavailable_when_missing_empty_or_unlistable(tmp_path) -> None:
    """Missing, empty (an unmounted mount point) and unlistable folders are unavailable; a folder with files is not."""
    from nomarr.components.infrastructure.path_comp import any_library_folder_unavailable

    def libraries(root: object) -> MagicMock:
        db = MagicMock()
        db.library.list_libraries.return_value = [SimpleNamespace(name="m", root_path=str(root))]
        return db

    empty, full, missing = tmp_path / "empty", tmp_path / "full", tmp_path / "missing"
    empty.mkdir()
    full.mkdir()
    (full / "a.flac").write_bytes(b"x")
    assert any_library_folder_unavailable([f"{empty}/a.flac"], libraries(empty)) is True
    assert any_library_folder_unavailable([f"{missing}/a.flac"], libraries(missing)) is True
    assert any_library_folder_unavailable([f"{full}/a.flac", f"{full}/b.flac"], libraries(full)) is False
    assert any_library_folder_unavailable(["/elsewhere/a.flac"], libraries(full)) is False
    with patch("nomarr.components.infrastructure.path_comp.os.scandir", side_effect=PermissionError("denied")):
        assert any_library_folder_unavailable([f"{full}/a.flac"], libraries(full)) is True


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_nested_library_that_is_unmounted_is_found_under_an_available_parent(tmp_path) -> None:
    """/music is fine and /music/usb is an empty mount point: a song under usb must not be skipped by the root prefix."""
    from nomarr.components.infrastructure.path_comp import any_library_folder_unavailable

    parent, usb = tmp_path / "music", tmp_path / "music" / "usb"
    usb.mkdir(parents=True)
    (parent / "a.flac").write_bytes(b"x")
    db = MagicMock()
    db.library.list_libraries.return_value = [
        SimpleNamespace(name="m", root_path=str(parent)),
        SimpleNamespace(name="u", root_path=str(usb)),
    ]
    assert any_library_folder_unavailable([f"{parent}/a.flac", f"{usb}/b.flac"], db) is True
    assert any_library_folder_unavailable([f"{parent}/a.flac"], db) is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_start_and_a_pause_cannot_interleave_before_the_task_is_registered() -> None:
    """pause() waits while a start is registering its task, so stop_and_wait always finds the run it must stop."""
    import threading

    service, _, bts, _ = _service([_item(0)])
    pause_done: list[bool] = []

    def register(_task: object) -> None:
        thread = threading.Thread(target=lambda: (service.pause(), pause_done.append(True)))
        thread.start()
        thread.join(0.3)
        assert not pause_done, "pause() got through while the start was still registering its task"
        service._pause_thread = thread  # type: ignore[attr-defined]

    bts.start_task.side_effect = register
    with patch.object(TextSearchService, "files", return_value=FILES):
        assert service.start_backfill() is True
    service._pause_thread.join(2)  # type: ignore[attr-defined]
    assert pause_done == [True]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_failing_promotion_inside_the_loop_does_not_fail_the_run() -> None:
    """The mid-run move to the searchable tier is quiet: an error there is logged, the run still finishes."""
    service, db, _, _ = _service([_item(i) for i in range(3)])
    db.ml.index_backbone_embeddings.side_effect = RuntimeError("index busy")
    with patch("nomarr.services.text_search_svc.VIBE_BACKFILL_PROMOTE_EVERY", 1):
        _run(service)
    assert (service._backfill.done, service._backfill.error) == (3, None)
    assert service._retry.failures == 0


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_no_start_is_accepted_while_paused_and_starts_work_again_after_resume() -> None:
    """A clear or removal pauses the service: neither the status poll nor a person's Build can start a run."""
    service, _, bts, _ = _service([_item(0)])
    with patch.object(TextSearchService, "files", return_value=FILES):
        service.pause()
        assert service.start_backfill(automatic=True) is False
        assert service.start_backfill() is False
        service.ensure_fresh()  # the status poll's nudge
        assert bts.start_task.call_count == 0
        service.resume()
        assert service.start_backfill() is True
    assert bts.start_task.call_count == 1


def _clear_facade() -> tuple[object, MagicMock]:
    from nomarr.facades.library import LibraryFacade

    calls = MagicMock()
    cfg = MagicMock()
    cfg.library_root = "/music"
    facade = LibraryFacade(cfg=cfg, db=calls.db, pipeline=calls.pipeline, file_watcher_service=calls.watchers)
    facade.data_services.text_search = calls.text_search
    calls.text_search.stop_and_wait.return_value = True
    return facade, calls


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
def test_a_clear_pauses_the_backfill_before_stopping_it_and_resumes_on_every_path() -> None:
    """Paused before stop_and_wait, resumed after the clear, and also when the clear itself raises."""
    facade, calls = _clear_facade()
    with patch("nomarr.facades.library.admin.clear_library_data", calls.clear):
        facade.clear_library_data()  # type: ignore[attr-defined]
    names = [n for n, _a, _k in calls.mock_calls]
    assert names.index("text_search.pause") < names.index("text_search.stop_and_wait") < names.index("clear")
    assert names.index("text_search.discard") < names.index("text_search.resume")

    facade, calls = _clear_facade()
    calls.clear.side_effect = RuntimeError("database down")
    with patch("nomarr.facades.library.admin.clear_library_data", calls.clear), pytest.raises(RuntimeError):
        facade.clear_library_data()  # type: ignore[attr-defined]
    assert calls.text_search.resume.call_count == 1


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
def test_removing_one_library_pauses_the_backfill_too() -> None:
    """The single-library removal runs in the same quiesce: paused first, resumed at the end."""
    facade, calls = _clear_facade()
    with patch("nomarr.facades.library.admin.delete_library", return_value=True):
        assert facade.delete_library(MagicMock()) is True  # type: ignore[attr-defined]
    names = [n for n, _a, _k in calls.mock_calls]
    assert names.index("text_search.pause") < names.index("text_search.stop_and_wait")
    assert names[-1] != "text_search.pause"
    assert calls.text_search.resume.call_count == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_one_corrupt_file_among_a_readable_library_is_remembered_not_a_failure() -> None:
    """The only missing song is unreadable: the run finishes normally and the song is counted as unreadable."""
    service, db, _, _ = _service([_item(0)])
    _run(service, unreadable={"/m/0.flac"})
    assert service._retry.failures == 0
    assert service._backfill.error is None
    status = _status(service, db)
    assert (status["missing"], status["unreadable"]) == (0, 1)
    assert status["build"]["waiting_retry"] is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_waiting_retry_is_false_when_no_song_is_missing_any_more() -> None:
    """After a failure whose missing songs then vanish, no retry will start, so none is reported as waiting."""
    service, db, _, _ = _service([_item(0)])
    service._retry.record_failure()
    assert _status(service, db)["build"]["waiting_retry"] is True
    service._pending.clear()  # type: ignore[attr-defined]
    assert _status(service, db)["build"]["waiting_retry"] is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_library_clear_resets_what_the_backfill_remembers() -> None:
    """After a clear nothing is remembered as unreadable, the retry count and progress start again."""
    service, _, _, _ = _service([_item(0), _item(1)])
    _run(service, unreadable={"/m/1.flac"})
    service._retry.record_failure()
    service.discard()
    assert service._unreadable == {}
    assert service._retry.failures == 0
    assert (service._backfill.done, service._backfill.skipped) == (0, 0)


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.unit
def test_a_library_clear_stops_and_waits_for_the_backfill_then_discards_it() -> None:
    """The text-search service is part of the quiesce and of the forgetting, in that order around the clear."""
    from nomarr.facades.library import LibraryFacade

    calls = MagicMock()
    cfg = MagicMock()
    cfg.library_root = "/music"
    facade = LibraryFacade(cfg=cfg, db=calls.db, pipeline=calls.pipeline, file_watcher_service=calls.watchers)
    facade.data_services.text_search = calls.text_search
    calls.text_search.stop_and_wait.return_value = True
    with patch("nomarr.facades.library.admin.clear_library_data", calls.clear):
        facade.clear_library_data()
    names = [n for n, _a, _k in calls.mock_calls]
    assert names.index("text_search.stop_and_wait") < names.index("clear") < names.index("text_search.discard")


def _unavailable(status: dict) -> str:
    service = MagicMock()
    service.readiness.return_value = (True, False)
    service.status.return_value = status
    with pytest.raises(TextSearchUnavailableError) as raised:
        TextSearchFacade(MagicMock(), service).search("rain", 5)
    return str(raised.value)


@pytest.mark.spec("20261223-060106-post-api-web-text-search-returns-the-library-songs-closest-to-a-descript")
@pytest.mark.unit
def test_the_503_message_is_true_in_each_state_of_the_backfill() -> None:
    """Each state says what is really going on, not always that the vectors are being made."""
    idle = {
        "running": False,
        "waiting_for_analysis": False,
        "gave_up": False,
        "mode": "on",
        "waiting_retry": False,
        "error": None,
    }
    base = {"missing": 0, "unreadable": 0}
    assert "stopped" in _unavailable({**base, "build": {**idle, "mode": "stopped"}})
    not_started = _unavailable({**base, "missing": 9, "build": {**idle, "mode": "not_started"}})
    assert "9 songs" in not_started
    assert "press Build" in not_started
    assert "background" in _unavailable({**base, "missing": 5, "build": {**idle, "running": True}})
    waiting = _unavailable({**base, "missing": 5, "build": {**idle, "running": True, "waiting_for_analysis": True}})
    assert "analysis of songs to finish" in waiting
    assert "failed (disk gone)" in _unavailable({**base, "build": {**idle, "gave_up": True, "error": "disk gone"}})
    assert "again by itself" in _unavailable({**base, "missing": 5, "build": {**idle, "waiting_retry": True}})
    assert "could not be read" in _unavailable({**base, "unreadable": 4, "build": idle})
    assert "No song has been analysed" in _unavailable({**base, "build": idle})
