"""Tests for the genre sound check: a song's nearest songs vote with their own genres."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
from nomarr.components.tagging.genre_sound_comp import (
    VOTERS,
    GenreFix,
    SongFixes,
    SongLabels,
    base_rates,
    group_fixes,
    labels_by_position,
    read_library,
    small_values,
    telling_values,
    unanimous,
    voters,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature

_LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")


def _song(i: int) -> SongIdentity:
    return SongIdentity(library=_LIB, normalized_path=f"{i}.flac")


def _labels(genres: tuple[str, ...], artist: str, album: str = "", title: str = "") -> SongLabels:
    return SongLabels(
        genres=genres, artist_key=artist.lower(), artist=artist, album=album, album_artist=artist, title=title
    )


def _index(neighbours: list[list[int]]) -> SoundNeighbourIndex:
    return SoundNeighbourIndex(
        backbone="effnet",
        songs=tuple(_song(i) for i in range(len(neighbours))),
        neighbours=np.array(neighbours, dtype=np.int32),
        similarity=np.zeros((len(neighbours), len(neighbours[0])), dtype=np.float16),
        signature=ColdVectorSignature(count=len(neighbours), last_updated_ms=0),
        built_at_ms=0,
    )


FAMILY_OF = {
    "Rock": "Rock",
    "Indie Rock": "Rock",
    "Rockabilly": "Rock",
    "Techno": "Electronic",
    "House": "Electronic",
    "Artcore": "Electronic",
}


# Spec: an album's tracks sound alike and share tags, so a song's own artist never votes on
# it; untagged songs carry no genre to vote with.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
@pytest.mark.proves("Neighbours by the same artist do not vote and only genre-bearing neighbours vote")
def test_voters_skip_the_songs_own_artist_and_untagged_songs() -> None:
    index = _index([[1, 2, 3, 4], [0, 2, 3, 4], [0, 1, 3, 4], [0, 1, 2, 4], [0, 1, 2, 3]])
    labels_at = [
        _labels(("Rock",), "A"),
        _labels(("Rock",), "A"),  # same artist
        _labels((), "B"),  # no genre
        _labels(("Techno",), "C"),
        _labels(("House",), "D"),
    ]

    assert voters(index, 0, labels_at, k=30) == [3, 4]
    assert voters(index, 0, labels_at, k=1) == [3]


# Spec: small values come fewest songs first, each with the genres its songs' voters tell
# (merge suggestions, scored against how common each genre is), never the value itself.
@pytest.mark.spec("20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen")
@pytest.mark.unit
@pytest.mark.proves("Genres carried by few songs are listed fewest songs first")
def test_small_values_fewest_songs_first_with_voter_suggestions() -> None:
    index = _index([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])
    labels = {
        _song(0): _labels(("Artcore",), "A"),
        _song(1): _labels(("Techno",), "B"),
        _song(2): _labels(("Techno", "House"), "C"),
        _song(3): _labels(("House",), "D"),
    }
    index_labels = labels_by_position(index, labels)

    total, page = small_values(index, index_labels, labels, FAMILY_OF, base=base_rates(index_labels), limit=2)

    assert total == 3
    assert [v.value for v in page] == ["Artcore", "House"]
    artcore = page[0]
    assert (artcore.songs, artcore.voters) == (1, 3)
    # House and Techno are each on 2 of 4 songs and carried by 2 of 3 voters: above expectation.
    assert [(v.name, v.votes) for v in artcore.values] == [("House", 2), ("Techno", 2)]
    assert artcore.families == (("Electronic", 3),)


# Spec: a small genre lists its songs, each with what its own sound-alikes tell, so songs can be
# played and fixed one by one; a song not in the index is listed with no voters.
@pytest.mark.spec("20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen")
@pytest.mark.unit
@pytest.mark.proves("a small genre expands to its songs, each with its own voters")
def test_small_values_list_each_song_with_its_own_voters() -> None:
    index = _index([[2, 3, 4], [2, 3, 4], [0, 1, 4], [0, 1, 4], [2, 3, 0]])
    labels = {
        _song(0): _labels(("Artcore",), "Zed", "Z", "z1"),
        _song(1): _labels(("Artcore",), "Amy", "A", "a1"),
        _song(2): _labels(("Techno",), "B"),
        _song(3): _labels(("House",), "C"),
        _song(4): _labels(("House",), "D"),
        _song(9): _labels(("Artcore",), "Mo", "M", "m1"),  # not analysed: not in the index
    }
    index_labels = labels_by_position(index, labels)

    _total, page = small_values(
        index, index_labels, labels, FAMILY_OF, base=base_rates(index_labels), limit=1, include=lambda v: v == "Artcore"
    )

    artcore = page[0]
    assert artcore.value == "Artcore"
    assert [(m.labels.title, m.voters) for m in artcore.members] == [("a1", 3), ("m1", 0), ("z1", 3)]
    amy = artcore.members[0]
    assert amy.song == _song(1)
    assert {v.name for v in amy.telling} <= {"Techno", "House"}
    assert all(v.name != "Artcore" for m in artcore.members for v in m.telling)
    assert artcore.members[1].telling == ()


# Spec: a kept small genre stops being listed and the kept view lists only it, so it can be listed
# again.
@pytest.mark.spec("20261221-073412-the-genre-sound-check-lists-small-genres-fewest-songs-first-with-the-gen")
@pytest.mark.unit
@pytest.mark.proves("the include filter applies before paging so totals and pages agree")
def test_small_values_include_filters_before_paging() -> None:
    index = _index([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])
    labels = {
        _song(0): _labels(("Artcore",), "A"),
        _song(1): _labels(("Techno",), "B"),
        _song(2): _labels(("Techno", "House"), "C"),
        _song(3): _labels(("House",), "D"),
    }
    index_labels = labels_by_position(index, labels)
    base = base_rates(index_labels)

    total, page = small_values(
        index, index_labels, labels, FAMILY_OF, base=base, limit=1, include=lambda v: v != "Artcore"
    )
    assert (total, [v.value for v in page]) == (2, ["House"])
    total, page = small_values(
        index, index_labels, labels, FAMILY_OF, base=base, limit=5, include=lambda v: v == "Artcore"
    )
    assert (total, [v.value for v in page]) == (1, ["Artcore"])


# Spec: labels come from the song's tags: artist falls back to album artist, genres keep order
# without blanks or repeats.


# Spec: sound-alikes are dominated by the genres on half the library; a genre tells something
# only by turning up more often than its share of the library predicts, and a rare genre
# turning up several times tells more than a common one turning up a bit more than usual.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
@pytest.mark.proves("ranked by binomial surprise relative to genre and family prevalence")
def test_telling_values_favour_rare_genres_over_common_ones() -> None:
    base = {"Rock": 0.5, "Neofolk": 0.002, "Pop": 0.3}
    [told] = telling_values([({"Rock": 18, "Neofolk": 3, "Pop": 5}, 30)], base, limit=5)

    assert [v.name for v in told] == ["Neofolk", "Rock"]  # Pop (5 of 30 vs 30%) is below expectation
    assert told[0].surprise > told[1].surprise
    assert (told[0].votes, told[0].voters, told[0].base) == (3, 30, 0.002)


def _fixes_fixture() -> tuple[SoundNeighbourIndex, list[SongLabels | None]]:
    # Songs 0-1: album "Off" by A, tagged Rock + Rockabilly, every voter Techno.
    # Song 2: album "Fine" by B, Rock, every voter Rock. Songs 3-4 Rock, 5-6 Techno.
    index = _index([[5, 6], [5, 6], [3, 4], [4, 2], [3, 2], [6, 0], [5, 1]])
    labels_at: list[SongLabels | None] = [
        _labels(("Rock", "Rockabilly"), "A", album="Off", title="a1"),
        _labels(("Rock", "Rockabilly"), "A", album="Off", title="a2"),
        _labels(("Rock",), "B", album="Fine", title="b1"),
        _labels(("Rock",), "C", album="C1"),
        _labels(("Rock",), "D", album="D1"),
        _labels(("Techno",), "E", album="E1"),
        _labels(("Techno",), "F", album="F1"),
    ]
    return index, labels_at


def _fixes_of(reading, song: SongIdentity) -> set[tuple[str, str]]:
    entry = next((e for e in reading.songs if e.song == song), None)
    return {(f.direction, f.genre) for f in entry.fixes} if entry else set()


# Spec: a song whose sound-alikes carry a family less often than a random song would gets every
# genre of that family as a remove fix (Chattahoochee: Rock and Rockabilly, both Rock family,
# so removing Rock alone still leaves Rockabilly to judge); a family its sound-alikes do carry
# is never offered for removal.
@pytest.mark.spec("20261221-073412-a-song-whose-voters-lack-a-genre-family-gets-every-genre-of-that-family-")
@pytest.mark.unit
@pytest.mark.proves(
    "every genre of that family as a remove fix, and a family its voters do carry is never offered for removal"
)
def test_remove_fixes_cover_every_genre_of_a_family_the_voters_lack() -> None:
    index, labels_at = _fixes_fixture()

    reading = read_library(index, labels_at, FAMILY_OF, base=base_rates(labels_at))

    assert {("remove", "Rock"), ("remove", "Rockabilly")} <= _fixes_of(reading, _song(0))
    [rock] = [f for e in reading.songs if e.song == _song(0) for f in e.fixes if f.genre == "Rock"]
    assert (rock.family, rock.votes, rock.voters) == ("Rock", 0, 2)
    assert rock.base == pytest.approx(5 / 7)
    assert rock.surprise == pytest.approx(-np.log10((2 / 7) ** 2))  # chance two random songs both lack Rock
    assert not {fix for fix in _fixes_of(reading, _song(2)) if fix[0] == "remove"}


# Spec: add fixes are genres a song's sound-alikes tell that it lacks, never a different spelling
# of one it carries; adds and removes share one scale (-log10 chance) so one list orders both.
@pytest.mark.spec("20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin")
@pytest.mark.unit
@pytest.mark.proves("never a respelling of one it carries")
def test_add_fixes_suggest_missing_genres_but_not_respellings() -> None:
    # Song 0 (Hip-Hop) and song 1 (Rock): every voter is Hip Hop + Trap.
    index = _index([[2, 3, 4], [2, 3, 4], [5, 6, 0], [5, 6, 1], [6, 5, 0], [2, 3, 4], [3, 4, 5]])
    labels_at: list[SongLabels | None] = [
        _labels(("Hip-Hop",), "A", album="X", title="x1"),
        _labels(("Rock",), "A", album="X", title="x2"),
        _labels(("Hip Hop", "Trap"), "B"),
        _labels(("Hip Hop", "Trap"), "C"),
        _labels(("Hip Hop", "Trap"), "D"),
        _labels(("Rock",), "E"),
        _labels(("Rock",), "F"),
    ]

    reading = read_library(index, labels_at, FAMILY_OF, base=base_rates(labels_at))

    assert {g for d, g in _fixes_of(reading, _song(0)) if d == "add"} == {"Trap"}  # "Hip Hop" respells "Hip-Hop"
    assert {g for d, g in _fixes_of(reading, _song(1)) if d == "add"} == {"Hip Hop", "Trap"}
    for entry in reading.songs:
        assert [f.surprise for f in entry.fixes] == sorted((f.surprise for f in entry.fixes), reverse=True)


# Spec: one list, grouped by album: a fix two or more of an album's songs share is offered once
# for those songs (one click fixes the album); each song keeps only the fixes it alone has;
# a dismissed fix leaves the list, and a shared fix one song dismissed is that song's no longer.
@pytest.mark.spec("20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album")
@pytest.mark.unit
@pytest.mark.proves("a dismissed fix leaves the list and a shared fix one song dismissed is no longer shared")
def test_group_fixes_shares_album_fixes_and_drops_dismissed_ones() -> None:
    index, labels_at = _fixes_fixture()
    reading = read_library(index, labels_at, FAMILY_OF, base=base_rates(labels_at))
    sizes = {("Off", "A"): 2}

    albums = group_fixes(reading.songs, sizes)

    off = albums[0]
    assert (off.album, off.songs_on_album) == ("Off", 2)  # strongest album first
    shared = {(f.direction, f.genre): f for f in off.shared}
    assert set(shared) >= {("remove", "Rock"), ("remove", "Rockabilly")}
    assert shared[("remove", "Rock")].songs == (_song(0), _song(1))
    assert (shared[("remove", "Rock")].votes, shared[("remove", "Rock")].voters) == (0, 4)
    assert all(("remove", "Rock") not in {(f.direction, f.genre) for f in e.fixes} for e in off.songs)

    dismissed = group_fixes(reading.songs, sizes, lambda song, fix: not (song == _song(1) and fix.genre == "Rock"))
    off = next(a for a in dismissed if a.album == "Off")
    assert ("remove", "Rock") not in {(f.direction, f.genre) for f in off.shared}
    [a1] = [e for e in off.songs if e.song == _song(0)]
    assert ("remove", "Rock") in {(f.direction, f.genre) for f in a1.fixes}


# Spec: albums rank by how strong their fixes are per song, not by how many songs they have:
# a shared fix's strength is its songs' mean surprise, so a 40-song album of weak fixes
# does not outrank a 2-song album of strong ones.
@pytest.mark.spec("20261221-073412-fixes-shared-by-songs-of-an-album-are-offered-once-for-the-album")
@pytest.mark.unit
@pytest.mark.proves("albums rank by mean surprise per song, not song count, while vote support is summed")
def test_albums_rank_by_mean_surprise_not_album_size() -> None:
    def fix(surprise: float) -> GenreFix:
        return GenreFix("add", "Classical", "Classical", 8, 10, 0.1, surprise)

    def entry(i: int, album: str, surprise: float) -> SongFixes:
        return SongFixes(_song(i), _labels(("Pop",), album, album=album), 10, (), (fix(surprise),))

    big = [entry(i, "Big", 3.0) for i in range(40)]
    small = [entry(100 + i, "Small", 5.0) for i in range(2)]

    albums = group_fixes(big + small, {("Big", "Big"): 40, ("Small", "Small"): 2})

    assert [a.album for a in albums] == ["Small", "Big"]
    assert albums[1].shared[0].strength == pytest.approx(3.0)
    assert (albums[1].shared[0].votes, albums[1].shared[0].voters) == (320, 400)  # support stays summed


# Spec: the genre popover shows the songs most typical of a genre: those carrying it whose
# sound-alikes carry it most, one per artist.
@pytest.mark.spec("20261221-061020-sound-based-genre-curation-derives-ranked-suggestions-from-stored-neighb")
@pytest.mark.unit
@pytest.mark.proves(
    "Typical-song examples for each genre rank songs by how many genre-bearing sound-neighbour voters carry the genre, with at most one example per artist"
)
def test_examples_are_the_songs_whose_voters_carry_the_genre_most() -> None:
    index, labels_at = _fixes_fixture()

    reading = read_library(index, labels_at, FAMILY_OF, base=base_rates(labels_at))

    rock = reading.examples["Rock"]
    assert [song for song, _votes, _n in rock] == [_song(2), _song(3), _song(4), _song(0)]  # song 1 is A again
    assert [votes for _song_, votes, _n in rock] == [2, 2, 2, 0]


# Spec: the genre popover scores "often with" over thousands of songs, where the chance of a
# count underflows to 0; the score stays finite (JSON has no infinity) instead of failing the request.
@pytest.mark.spec("20261221-073412-add-fixes-are-genres-the-voters-tell-that-the-song-lacks-never-respellin")
@pytest.mark.unit
@pytest.mark.proves("Scores stay finite when the chance underflows to 0")
def test_telling_values_stay_finite_when_the_chance_underflows() -> None:
    [told] = telling_values([({"Rock": 5000}, 5000)], {"Rock": 0.001}, limit=1)

    assert told[0].surprise == 300.0


# Spec: unanimous fixes list before stronger non-unanimous ones, whatever the number of songs: a
# remove fix with 0 of N voters or an add fix with N of N sorts ahead of every other fix, for
# albums, shared fixes, songs and the fixes inside a song; a shared fix is unanimous only when every
# song in it is.
@pytest.mark.spec("20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides")
@pytest.mark.unit
@pytest.mark.proves("Unanimous fixes list before all others, however few songs they touch")
def test_unanimous_fixes_list_before_stronger_non_unanimous_ones() -> None:
    def fix(direction: str, genre: str, votes: int, voters: int, surprise: float) -> GenreFix:
        return GenreFix(direction, genre, genre, votes, voters, 0.2, surprise)  # type: ignore[arg-type]

    def entry(i: int, album: str, *fixes: GenreFix) -> SongFixes:
        return SongFixes(_song(i), _labels(("Pop",), album, album=album, title=f"t{i}"), 60, (), fixes)

    weak_but_unanimous = fix("remove", "Rock", 0, 60, 2.0)
    strong_not_unanimous = fix("remove", "Jazz", 1, 60, 9.0)
    songs = [
        entry(0, "Strong", strong_not_unanimous),
        entry(1, "Unan", fix("add", "Metal", 59, 60, 8.0)),
        entry(2, "Unan", fix("add", "Punk", 59, 60, 5.0), weak_but_unanimous),
        entry(3, "Mixed", fix("remove", "Folk", 0, 60, 7.0)),
        entry(4, "Mixed", fix("remove", "Folk", 3, 60, 7.0)),
    ]
    songs[2] = SongFixes(songs[2].song, songs[2].labels, 60, (), (weak_but_unanimous, songs[2].fixes[0]))

    albums = group_fixes(songs, {})

    assert [a.album for a in albums] == ["Unan", "Strong", "Mixed"]
    unan = albums[0]
    # song 2's first fix is unanimous, song 1's (59/60) is not despite higher surprise
    assert [e.song for e in unan.songs] == [_song(2), _song(1)]
    assert [f.genre for f in unan.songs[0].fixes] == ["Rock", "Punk"]
    mixed = albums[2]
    assert [(f.genre, f.votes) for f in mixed.shared] == [("Folk", 3)]  # 0 + 3 votes: not every song unanimous


# Spec: unanimous needs the full voter count: 0 of 3 is too few voters to be sure, so it does not
# jump ahead of 1 of 60; a shared fix is unanimous only when each of its songs had the full count.
@pytest.mark.spec("20261221-012441-genre-curation-lists-unanimous-fixes-first-with-60-voters-on-both-sides")
@pytest.mark.unit
@pytest.mark.proves("A fix is unanimous when all voters exist and agree completely")
def test_unanimous_needs_the_full_voter_count() -> None:
    assert unanimous("remove", 0, VOTERS)
    assert unanimous("add", VOTERS, VOTERS)
    assert not unanimous("remove", 0, 3)
    assert not unanimous("add", 3, 3)
    assert unanimous("remove", 0, 2 * VOTERS, songs=2)
    assert not unanimous("remove", 0, VOTERS + 3, songs=2)

    def fix(genre: str, votes: int, voters: int, surprise: float) -> GenreFix:
        return GenreFix("remove", genre, genre, votes, voters, 0.2, surprise)

    few = SongFixes(_song(0), _labels(("Pop",), "A", album="Few", title="t0"), 3, (), (fix("Rock", 0, 3, 1.0),))
    full = SongFixes(
        _song(1), _labels(("Pop",), "B", album="Full", title="t1"), VOTERS, (), (fix("Jazz", 1, VOTERS, 9.0),)
    )

    assert [a.album for a in group_fixes([few, full], {})] == ["Full", "Few"]


@pytest.mark.spec("20261224-111124-songs-without-an-album-never-share-a-genre-fix")
@pytest.mark.proves("Songs without an album tag never share a fix;")
@pytest.mark.unit
def test_songs_without_an_album_tag_never_share_a_fix() -> None:
    """Singles by one artist are not one album: the same fix on two of them is offered per song."""
    remove_rock = GenreFix("remove", "Rock", "Rock", 0, 60, 0.2, 5.0)  # type: ignore[arg-type]
    songs = [SongFixes(_song(i), _labels(("Rock",), "Solo", title=f"t{i}"), 60, (), (remove_rock,)) for i in range(2)]

    albums = group_fixes(songs, {("", "Solo"): 2})

    assert len(albums) == 2
    assert all(not a.shared and a.songs_on_album == 1 for a in albums)
