"""Duplicate groups: evidence in order of trust, suggestions only, reviewed pairs stay away."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.library.duplicate_groups_comp import (
    build_groups,
    copy_rank_key,
    sound_pairs,
    sound_similarity_lookup,
)
from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.helpers.dto.duplicate_dto import DuplicateSongFacts, EvidenceGroup, SoundPair

_LIB = LibraryIdentity(library_uuid="123e4567-e89b-42d3-a456-426614174000")


def song(name: str) -> SongIdentity:
    return SongIdentity(library=_LIB, normalized_path=name)


def facts(
    name: str, *, size: int = 4_000_000, seconds: float | None = 200.0, title: str = "Title"
) -> DuplicateSongFacts:
    return DuplicateSongFacts(
        song=song(name),
        path=f"/music/{name}",
        file_size=size,
        duration_seconds=seconds,
        title=title,
        artist="Artist",
        album="Album",
        recording_id=None,
    )


def table(*names: str, **overrides: dict) -> dict[SongIdentity, DuplicateSongFacts]:
    return {song(n): facts(n, **overrides.get(n, {})) for n in names}


class TestGrouping:
    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves("Songs tied through others form one group")
    def test_recording_and_fingerprint_evidence_join_into_one_group(self) -> None:
        f = table("a.opus", "b.opus", "c.opus")
        groups, reviewed = build_groups(
            [
                EvidenceGroup("recording", (song("a.opus"), song("b.opus"))),
                EvidenceGroup("fingerprint", (song("b.opus"), song("c.opus"))),
            ],
            [],
            f,
            set(),
        )
        assert reviewed == 0
        assert len(groups) == 1
        assert {m.song.path for m in groups[0].members} == {"/music/a.opus", "/music/b.opus", "/music/c.opus"}
        assert groups[0].strength == "recording"
        assert groups[0].evidence == ("recording", "fingerprint")

        # Two groups that both have evidence of their own become one when something ties them.
        pairs = [EvidenceGroup("recording", (song("a"), song("b"))), EvidenceGroup("recording", (song("c"), song("d")))]
        tie = EvidenceGroup("fingerprint", (song("b"), song("c")))
        groups, _ = build_groups([*pairs, tie], [], table("a", "b", "c", "d"), set())
        assert [{m.song.path for m in g.members} for g in groups] == [{"/music/a", "/music/b", "/music/c", "/music/d"}]

    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves("groups tied by the most trusted evidence come first")
    def test_groups_are_listed_strongest_evidence_first(self) -> None:
        f = table("s1", "s2", "f1", "f2", "r1", "r2")
        groups, _ = build_groups(
            [
                EvidenceGroup("fingerprint", (song("f1"), song("f2"))),
                EvidenceGroup("recording", (song("r1"), song("r2"))),
            ],
            [SoundPair(song("s1"), song("s2"), 0.999)],
            f,
            set(),
        )
        assert [g.strength for g in groups] == ["recording", "fingerprint", "sound"]

    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves(
        "A fingerprint covers only the first minute, which a radio edit and an extended mix can share, so it counts only when both lengths are known and differ by at most 2 seconds."
    )
    def test_sound_pair_needs_known_similar_lengths(self) -> None:
        f = table("a", "b", "c", "d", b={"seconds": 201.0}, c={"seconds": 230.0}, d={"seconds": None})
        pairs = [
            SoundPair(song("a"), song("b"), 0.999),
            SoundPair(song("a"), song("c"), 0.999),
            SoundPair(song("a"), song("d"), 0.999),
        ]
        groups, _ = build_groups([], pairs, f, set())
        assert len(groups) == 1
        assert {m.song.song.normalized_path for m in groups[0].members} == {"a", "b"}
        assert groups[0].strength == "sound"

    @pytest.mark.parametrize(
        ("one", "other", "tied"),
        [
            ("Get Down (You\u2019re the One)", "get down (You're The One)", True),
            ("Falling Up", "Falling Up (English ver.)", False),
            ("An Interlude", "An Interlude (instrumental)", False),
            ("Love Me", "F**k Me", False),
            ("", "", False),
        ],
    )
    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves("a match by vectors (cosine similarity of at least 0.995) also needs the same title")
    def test_sound_ties_only_songs_with_the_same_title(self, one: str, other: str, tied: bool) -> None:
        """The vectors do not hear language or lyrics; these pairs scored 0.995 or more in a real library."""
        f = table("a", "b", a={"title": one}, b={"title": other})
        groups, _ = build_groups([], [SoundPair(song("a"), song("b"), 0.999)], f, set())
        assert bool(groups) is tied

    @pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
    @pytest.mark.proves(
        "A fingerprint covers only the first minute, which a radio edit and an extended mix can share, so it counts only when both lengths are known and differ by at most 2 seconds."
    )
    def test_a_shared_first_minute_needs_known_similar_lengths(self) -> None:
        """The fingerprint covers the first minute only: a radio edit and an extended mix can share it."""
        names = ("radio", "extended", "radio copy", "extended copy", "unknown")
        f = table(
            *names,
            radio={"seconds": 210.0},
            extended={"seconds": 420.0},
            **{"radio copy": {"seconds": 210.4}, "extended copy": {"seconds": 419.0}, "unknown": {"seconds": None}},
        )
        groups, _ = build_groups([EvidenceGroup("fingerprint", tuple(song(n) for n in names))], [], f, set())
        assert {frozenset(m.song.song.normalized_path for m in g.members) for g in groups} == {
            frozenset({"radio", "radio copy"}),
            frozenset({"extended", "extended copy"}),
        }


class TestSuggestion:
    @pytest.mark.spec("20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-")
    @pytest.mark.proves("FLAC before anything else, then higher bitrate, larger file, then path")
    def test_lossless_then_bitrate_decide_the_suggested_copy(self) -> None:
        flac = facts("x.flac", size=30_000_000)
        opus = facts("x.opus", size=3_000_000)
        mp3 = facts("x.mp3", size=8_000_000)
        assert min([opus, mp3, flac], key=copy_rank_key) is flac
        assert min([opus, mp3], key=copy_rank_key) is mp3
        # Same format and bitrate (320 kbps): the larger file, then the first path.
        shorter = facts("a.mp3", size=8_000_000, seconds=200.0)
        longer = facts("b.mp3", size=8_080_000, seconds=202.0)
        assert min([shorter, longer], key=copy_rank_key) is longer
        assert min([facts("d.mp3"), facts("c.mp3")], key=copy_rank_key).path == "/music/c.mp3"

    @pytest.mark.spec("20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-")
    @pytest.mark.proves("FLAC before anything else, then higher bitrate, larger file, then path")
    def test_one_member_is_suggested_and_the_rest_show_their_differences(self) -> None:
        f = {song("a.flac"): facts("a.flac", size=30_000_000), song("b.opus"): facts("b.opus", seconds=203.0)}
        sim = {frozenset({song("a.flac"), song("b.opus")}): 0.7}
        groups, _ = build_groups(
            [EvidenceGroup("recording", (song("a.flac"), song("b.opus")))],
            [],
            f,
            set(),
            lambda a, b: sim.get(frozenset({a, b})),
        )
        keeper, other = groups[0].members
        assert keeper.suggested_keeper and keeper.song.path.endswith("a.flac")
        assert not other.suggested_keeper
        assert other.duration_diff_s == pytest.approx(3.0)
        assert other.sound_similarity == 0.7
        assert other.sound_doubt is True

    @pytest.mark.spec("20261223-054122-a-duplicate-group-shows-how-its-files-differ-and-only-suggests-which-to-")
    @pytest.mark.proves("A member below 0.95 similarity to it is flagged as possibly a different recording.")
    def test_similar_sound_raises_no_doubt(self) -> None:
        f = table("a.flac", "b.flac")
        groups, _ = build_groups(
            [EvidenceGroup("fingerprint", (song("a.flac"), song("b.flac")))], [], f, set(), lambda _a, _b: 0.999
        )
        assert not any(m.sound_doubt for m in groups[0].members)

    @pytest.mark.spec("20261224-111054-the-page-says-when-songs-were-left-out-of-a-playlist-file")
    @pytest.mark.proves(
        "a list is cut to a limit, or songs cannot be found by search yet, the page says how many of all songs are covered"
    )
    def test_a_huge_group_is_cut_and_says_so(self) -> None:
        names = [f"s{i}" for i in range(60)]
        groups, _ = build_groups([EvidenceGroup("recording", tuple(song(n) for n in names))], [], table(*names), set())
        assert len(groups[0].members) == 50
        assert groups[0].truncated == 10


class TestReviewed:
    @pytest.mark.spec("20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro")
    @pytest.mark.proves("Every pair of the group is stored as reviewed.")
    def test_a_group_with_every_pair_reviewed_is_not_listed(self) -> None:
        f = table("a", "b", "c")
        ev = [EvidenceGroup("recording", (song("a"), song("b"), song("c")))]
        every = {
            frozenset({song("a"), song("b")}),
            frozenset({song("a"), song("c")}),
            frozenset({song("b"), song("c")}),
        }
        groups, reviewed = build_groups(ev, [], f, every)
        assert groups == [] and reviewed == 1

    @pytest.mark.spec("20261223-054122-keeping-both-copies-is-remembered-per-pair-and-a-new-copy-brings-the-gro")
    @pytest.mark.proves("A song added to the group has unreviewed pairs, so the group is listed again.")
    def test_a_new_copy_brings_the_group_back(self) -> None:
        f = table("a", "b", "c")
        ev = [EvidenceGroup("recording", (song("a"), song("b"), song("c")))]
        only_old_pair = {frozenset({song("a"), song("b")})}
        groups, reviewed = build_groups(ev, [], f, only_old_pair)
        assert len(groups) == 1 and reviewed == 0


@pytest.mark.spec("20261223-054122-duplicate-groups-are-tied-by-evidence-in-a-fixed-order-of-trust-and-show")
@pytest.mark.proves("cosine similarity of at least 0.995")
def test_sound_pairs_come_from_the_index_once_each() -> None:
    songs = tuple(song(n) for n in ("a", "b", "c"))
    neighbours = np.array([[1, 2], [0, 2], [1, 0]], dtype=np.int32)
    similarity = np.array([[0.999, 0.99], [0.999, 0.4], [0.4, 0.99]], dtype=np.float16)
    index = SoundNeighbourIndex(
        backbone="effnet",
        songs=songs,
        neighbours=neighbours,
        similarity=similarity,
        signature=ColdVectorSignature(count=3, last_updated_ms=0),
        built_at_ms=0,
    )
    pairs = sound_pairs(index)
    assert [(p.a.normalized_path, p.b.normalized_path) for p in pairs] == [("a", "b")]  # 0.99 is not enough
    exactly = float(np.float16(0.99))
    at_the_bar = sound_pairs(index, min_similarity=exactly)
    assert {(p.a.normalized_path, p.b.normalized_path) for p in at_the_bar} == {("a", "b"), ("a", "c")}
    lookup = sound_similarity_lookup(index)
    assert lookup(song("b"), song("c")) == pytest.approx(0.4, abs=1e-3)
    assert lookup(song("a"), song("zzz")) is None
