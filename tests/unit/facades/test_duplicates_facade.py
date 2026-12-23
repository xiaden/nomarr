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
SPEC = "20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t"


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


@pytest.mark.spec("20261223-054122-removing-duplicates-deletes-only-the-files-the-user-named-from-a-group-t")
class TestRemoveGuards:
    def test_the_kept_song_cannot_be_removed(self) -> None:
        f, _ = facade()
        with pytest.raises(ValueError, match="at least one other"):
            f.remove(tok("a"), [tok("a"), tok("b")])

    def test_songs_outside_the_group_are_refused(self) -> None:
        f, db = facade()
        with pytest.raises(ValueError, match="no longer duplicates"):
            f.remove(tok("a"), [tok("zzz")])
        db.library.remove_song.assert_not_called()

    def test_a_library_set_not_to_change_files_is_refused(self) -> None:
        f, _ = facade(write_mode="none")
        with pytest.raises(ValueError, match="not to change files"):
            f.remove(tok("a"), [tok("b")])

    def test_a_scanning_library_is_a_conflict(self) -> None:
        f, _ = facade(scan_state="scanning")
        with pytest.raises(LibraryOperationConflict):
            f.remove(tok("a"), [tok("b")])

    def test_a_group_the_user_named_runs_the_removal(self, monkeypatch: pytest.MonkeyPatch) -> None:
        f, _ = facade()
        calls: list[list[SongIdentity]] = []

        def fake(db, keep, songs):
            assert keep == ident("a")
            calls.append(list(songs))
            return RemovalResult(removed=len(songs), failed=())

        monkeypatch.setattr("nomarr.facades.duplicates.remove_duplicate_songs_workflow", fake)
        result = f.remove(tok("a"), [tok("b"), tok("c")])
        assert result.removed == 2
        assert calls == [[ident("b"), ident("c")]]

    def test_a_song_tied_to_the_kept_one_only_through_another_is_refused(self) -> None:
        # a~b by recording ID, b~c by fingerprint: one group, but c is no copy of a that anything shows.
        f, db = facade(tied=(("a", "b"), ("b", "c")))
        with pytest.raises(ValueError, match="only through another copy"):
            f.remove(tok("a"), [tok("c")])
        db.library.remove_song.assert_not_called()
