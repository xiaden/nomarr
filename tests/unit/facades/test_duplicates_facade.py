"""Removing duplicates is refused unless the user's choice still describes a duplicate group."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from nomarr.facades.duplicates import DuplicatesFacade
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.duplicate_dto import (
    DuplicateGroup,
    DuplicateMember,
    DuplicateScan,
    DuplicateSongFacts,
    EvidenceGroup,
    RemovalResult,
)
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.song_locator_codec import encode_song_locator

UUID = "123e4567-e89b-42d3-a456-426614174000"
LIB = LibraryIdentity(library_uuid=UUID, name="L", root_path="/m")


def ident(name: str) -> SongIdentity:
    return SongIdentity(library=LIB, normalized_path=name)


def member(name: str) -> DuplicateMember:
    facts = DuplicateSongFacts(ident(name), f"/m/{name}", 1, 1.0, name, "a", "b", None)
    return DuplicateMember(facts, False, None, False, None)


def facade(
    *,
    write_mode: str = "full",
    scan_state: str = "scanned",
    group: tuple[str, ...] = ("a", "b", "c"),
    tied: tuple[tuple[str, ...], ...] | None = None,
):
    """*tied*: the recording-ID evidence; by default one piece tying the whole group."""
    db = MagicMock()
    db.library.duplicates.exact_evidence.return_value = [
        EvidenceGroup("recording", tuple(ident(n) for n in names)) for names in (tied or (group,))
    ]
    db.library.duplicates.song_facts.return_value = {}
    db.library.get_library_by_uuid.return_value = SimpleNamespace(name="L", root_path="/m", file_write_mode=write_mode)
    pipeline = MagicMock()
    pipeline.get_pipeline_status.return_value = SimpleNamespace(scan_state=scan_state, tag_write_state="written")
    neighbours = MagicMock()
    neighbours.ensure_fresh.return_value = None  # no sound index: only exact evidence ties songs
    f = DuplicatesFacade(db, neighbours, pipeline)
    f.scan = lambda **_kw: DuplicateScan(  # type: ignore[method-assign]
        groups=(DuplicateGroup("recording", ("recording",), tuple(member(n) for n in group)),),
        sound_index_ready=True,
        dismissed_groups=0,
    )
    return f, db


def tok(name: str) -> str:
    return encode_song_locator(ident(name))


class TestRemoveGuards:
    @pytest.mark.spec("20261224-111039-removing-duplicates-never-deletes-the-last-copy")
    @pytest.mark.proves("Removing duplicates never deletes the last copy")
    def test_the_kept_song_cannot_be_removed(self) -> None:
        f, _ = facade()
        with pytest.raises(ValueError, match="at least one other"):
            f.remove(tok("a"), [tok("a"), tok("b")])

    @pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
    @pytest.mark.proves("The kept song and the removed ones must still be in one duplicate group")
    def test_songs_outside_the_group_are_refused(self) -> None:
        f, db = facade()
        with pytest.raises(ValueError, match="no longer duplicates"):
            f.remove(tok("a"), [tok("zzz")])
        db.library.remove_song.assert_not_called()

    @pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
    @pytest.mark.proves("and in a library that is set not to change files")
    def test_a_library_set_not_to_change_files_is_refused(self) -> None:
        f, _ = facade(write_mode="none")
        with pytest.raises(ValueError, match="not to change files"):
            f.remove(tok("a"), [tok("b")])

    @pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
    @pytest.mark.proves("It is also refused while the library scans or writes tags")
    def test_a_scanning_library_is_a_conflict(self) -> None:
        f, _ = facade(scan_state="scanning")
        with pytest.raises(LibraryOperationConflict):
            f.remove(tok("a"), [tok("b")])

    @pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
    @pytest.mark.proves(
        "each removed song must match the kept one itself and not only through a third copy, or the removal is refused"
    )
    def test_a_song_tied_to_the_kept_one_only_through_another_is_refused(self) -> None:
        # a~b by recording ID, b~c by fingerprint: one group, but c is no copy of a that anything shows.
        f, db = facade(tied=(("a", "b"), ("b", "c")))
        with pytest.raises(ValueError, match="only through another copy"):
            f.remove(tok("a"), [tok("c")])
        db.library.remove_song.assert_not_called()

    @pytest.mark.parametrize(("seconds", "removed"), [(210.5, True), (420.0, False), (None, False)])
    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves("it counts only when both lengths are known and differ by at most 2 seconds")
    def test_a_fingerprint_ties_only_songs_of_the_same_length(
        self, monkeypatch: pytest.MonkeyPatch, seconds: float | None, removed: bool
    ) -> None:
        f, db = facade(group=("a", "b"))
        db.library.duplicates.exact_evidence.return_value = [EvidenceGroup("fingerprint", (ident("a"), ident("b")))]
        db.library.duplicates.song_facts.return_value = {
            ident(n): DuplicateSongFacts(ident(n), f"/m/{n}", 1, length, n, "a", "b", None)
            for n, length in (("a", 210.0), ("b", seconds))
        }
        workflow = MagicMock(return_value=RemovalResult(removed=1, failed=()))
        monkeypatch.setattr("nomarr.facades.duplicates.remove_duplicate_songs_workflow", workflow)
        if removed:
            assert f.remove(tok("a"), [tok("b")]).removed == 1
        else:
            with pytest.raises(ValueError, match="only through another copy"):
                f.remove(tok("a"), [tok("b")])
            workflow.assert_not_called()

    @pytest.mark.parametrize(("title", "removed"), [("Falling up", True), ("Falling Up (English ver.)", False)])
    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves("a match by vectors (cosine similarity of at least 0.995) also needs the same title")
    def test_a_sound_match_ties_only_songs_with_the_same_title(
        self, monkeypatch: pytest.MonkeyPatch, title: str, removed: bool
    ) -> None:
        f, db = facade(group=("a", "b"))
        db.library.duplicates.exact_evidence.return_value = []
        db.library.duplicates.song_facts.return_value = {
            ident(n): DuplicateSongFacts(ident(n), f"/m/{n}", 1, 200.0, t, "a", "b", None)
            for n, t in (("a", "Falling Up"), ("b", title))
        }
        monkeypatch.setattr("nomarr.facades.duplicates.sound_similarity_lookup", lambda _index: lambda _a, _b: 0.999)
        f._neighbours.ensure_fresh.return_value = MagicMock()
        workflow = MagicMock(return_value=RemovalResult(removed=1, failed=()))
        monkeypatch.setattr("nomarr.facades.duplicates.remove_duplicate_songs_workflow", workflow)
        if removed:
            assert f.remove(tok("a"), [tok("b")]).removed == 1
        else:
            with pytest.raises(ValueError, match="only through another copy"):
                f.remove(tok("a"), [tok("b")])
            workflow.assert_not_called()


@pytest.mark.spec("20261224-111039-removing-duplicates-never-deletes-the-last-copy")
@pytest.mark.proves(
    "Removals run one at a time, so two opposite choices can never each delete the copy the other keeps."
)
def test_two_removals_never_run_at_the_same_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opposite choices from two tabs must not interleave, or each deletes the copy the other keeps."""
    import threading

    f, _ = facade(group=("a", "b"))
    inside = 0
    overlapped = threading.Event()
    first_in = threading.Event()
    release = threading.Event()

    def workflow(_db, _keep, _songs):
        nonlocal inside
        inside += 1
        if inside > 1:
            overlapped.set()
        first_in.set()
        release.wait(timeout=2)
        inside -= 1
        return RemovalResult(removed=1, failed=())

    monkeypatch.setattr("nomarr.facades.duplicates.remove_duplicate_songs_workflow", workflow)
    threads = [
        threading.Thread(target=f.remove, args=(tok("a"), [tok("b")])),
        threading.Thread(target=f.remove, args=(tok("b"), [tok("a")])),
    ]
    threads[0].start()
    assert first_in.wait(timeout=2)
    threads[1].start()
    overlapped.wait(timeout=0.3)
    release.set()
    for t in threads:
        t.join(timeout=3)

    assert not overlapped.is_set()


def _keep_both_facade(shown: tuple[str, ...], hidden: tuple[str, ...]):
    f, db = facade(group=shown)
    db.library.duplicates.dismiss_pairs.return_value = 0
    f.scan = lambda **_kw: DuplicateScan(  # type: ignore[method-assign]
        groups=(
            DuplicateGroup(
                "recording",
                ("recording",),
                tuple(member(n) for n in shown),
                truncated=len(hidden),
                hidden_songs=tuple(ident(n) for n in hidden),
            ),
        ),
        sound_index_ready=True,
        dismissed_groups=0,
    )
    return f, db


def _dismissed(db: MagicMock) -> set[frozenset[SongIdentity]]:
    (pairs,), _ = db.library.duplicates.dismiss_pairs.call_args
    return {frozenset(pair) for pair in pairs}


@pytest.mark.spec("20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro")
@pytest.mark.proves(
    "A very large group shows only its first songs; keeping it then covers the songs that are not shown too"
)
def test_keeping_the_shown_songs_of_a_cut_off_group_covers_the_hidden_ones() -> None:
    f, db = _keep_both_facade(("a", "b", "c"), ("x", "y"))

    f.keep_both([tok("a"), tok("b"), tok("c")])

    everyone = [ident(n) for n in ("a", "b", "c", "x", "y")]
    assert _dismissed(db) == {frozenset({p, q}) for i, p in enumerate(everyone) for q in everyone[i + 1 :]}


@pytest.mark.spec("20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro")
@pytest.mark.proves("Every pair of the group is stored as reviewed.")
def test_keeping_part_of_a_group_marks_only_the_songs_sent() -> None:
    f, db = _keep_both_facade(("a", "b", "c"), ("x",))

    f.keep_both([tok("a"), tok("b")])

    assert _dismissed(db) == {frozenset({ident("a"), ident("b")})}
