"""Check genre tags against how songs sound: each song's nearest songs vote with their own genres.

A song's voters are its nearest songs by sound (``ml_sound_neighbour_comp``)
that carry a genre, skipping songs by the same artist: an album's tracks sound
alike and share their tags, so they would vouch for each other's mistakes. The
first ``VOTERS`` such songs vote.

Raw vote counts favour the genres on half the library (Rock, Pop). What a
song's voters *tell* is how surprising each genre's count is given how common
it is: the chance that at least that many of the voters would carry it if they
were drawn at random from the library (binomial tail), reported as
``-log10`` of that chance. Only genres above their expected count tell
anything.

Two readings come out of the votes, both ranked, never cut off:

- **Genre fixes** (``read_library``): for every song, the genres to remove,
  families its voters carry less often than a random song's would ("0 of 60
  sound-alikes are Rock"), and the genres to add, genres its voters tell that
  it lacks. Both are scored as ``-log10`` of the chance of so few (remove) or
  so many (add) by chance, so one list orders them together. ``group_fixes``
  groups them by album; a fix two or more of an album's songs share is
  offered for those songs at once.
- **Small values**: genre values ordered by how few songs carry them, each
  with the values its songs' voters tell, as merge suggestions.
"""

from __future__ import annotations

import heapq
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import numpy as np
from scipy.stats import binom

from nomarr.components.playlist_import.metadata_normalizer_comp import normalize_artist

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity

# Voters per song: a guess, not a measured number. The index keeps more neighbours (NEIGHBOURS) so that
# skipping same-artist and untagged ones still leaves the full count for nearly every song. Measured on 42,881
# genre-tagged songs: 60 neighbours gave 1.6% of songs all 60 voters (median 49); 200 neighbours give 99.3%
# (median 60, none under 5).
VOTERS = 60
SUGGESTIONS_PER_SONG = 3
SONGS_PER_SMALL_VALUE = 50
EXAMPLES_PER_GENRE = 5
# A chance below 1e-300 underflows to 0, whose -log10 is infinite (not valid JSON); report it as 300.
SURPRISE_CEILING = 300.0
LABEL_TAGS = ("genre", "artist", "album", "album_artist", "albumartist", "title")


@dataclass(frozen=True, slots=True)
class SongLabels:
    """The tags a vote needs for one song."""

    genres: tuple[str, ...]
    artist_key: str  # normalized artist; "" when unknown
    artist: str
    album: str
    album_artist: str
    title: str


@dataclass(frozen=True, slots=True)
class TellingValue:
    """A genre among a song's voters, scored by how unlikely its count is by chance."""

    name: str
    votes: int
    voters: int
    base: float  # share of genre-tagged songs carrying it
    surprise: float  # -log10 P(at least `votes` of `voters` random songs carry it)


Direction = Literal["add", "remove"]


@dataclass(frozen=True, slots=True)
class GenreFix:
    """One suggested change to a song's genres, with the vote behind it.

    ``remove``: ``votes`` of ``voters`` carry the genre's family, ``base`` is the
    family's share of the library, ``surprise`` is ``-log10`` of the chance of
    at most that many. ``add``: the same for the genre itself, at least that many.
    """

    direction: Direction
    genre: str
    family: str
    votes: int
    voters: int
    base: float
    surprise: float


@dataclass(frozen=True, slots=True)
class SongFixes:
    """A song's suggested genre changes, and what its voters tell (most telling first)."""

    song: SongIdentity
    labels: SongLabels
    voters: int
    telling: tuple[TellingValue, ...]
    fixes: tuple[GenreFix, ...]  # strongest first


@dataclass(frozen=True, slots=True)
class LibraryReading:
    """Every song's fixes, and each genre's most typical songs (the most voters carrying it)."""

    songs: tuple[SongFixes, ...]  # songs with at least one fix
    examples: dict[str, tuple[tuple[SongIdentity, int, int], ...]]  # genre -> (song, votes, voters), most typical first


@dataclass(frozen=True, slots=True)
class SharedFix:
    """A fix two or more songs of one album share.

    ``votes`` and ``voters`` are summed over its songs; ``strength`` is their
    mean surprise, so a long album does not outrank a short one just by size.
    """

    direction: Direction
    genre: str
    family: str
    songs: tuple[SongIdentity, ...]
    votes: int
    voters: int
    base: float
    strength: float


@dataclass(frozen=True, slots=True)
class AlbumFixes:
    """An album's suggested changes: shared ones, then each song with the fixes it alone has."""

    album: str
    album_artist: str
    songs_on_album: int  # songs on the album in the library, whether or not listed
    strength: float  # the strongest shared fix or single song fix
    unanimous: bool  # some fix here has every voter agreeing; such albums list first
    shared: tuple[SharedFix, ...]  # strongest first
    songs: tuple[SongFixes, ...]  # every listed song, strongest first; ``fixes`` hold only unshared ones


@dataclass(frozen=True, slots=True)
class SmallValueSong:
    """One song carrying a small genre value, and what its own voters tell."""

    song: SongIdentity
    labels: SongLabels
    voters: int  # 0 when the song is not in the index yet
    telling: tuple[TellingValue, ...]  # other genre values its voters tell, most telling first


@dataclass(frozen=True, slots=True)
class SmallValue:
    """A genre value, the songs carrying it, and what their voters carry."""

    value: str
    family: str
    songs: int
    voters: int
    values: tuple[TellingValue, ...]  # other genre values the voters tell, most telling first
    families: tuple[tuple[str, int], ...]
    members: tuple[SmallValueSong, ...]  # the first SONGS_PER_SMALL_VALUE songs, by artist, album, title


def unanimous(direction: Direction, votes: int, voters: int, songs: int = 1) -> bool:
    """Whether a full set of voters all agree: none carry the family (remove) or all carry the genre (add).

    Only a full ``VOTERS`` per song counts: 0 of 3 is too few voters to be sure.
    Works on a shared fix's counts summed over *songs* too: the sums agree only
    when every song's did.
    """
    return voters == VOTERS * songs and (votes == 0 if direction == "remove" else votes == voters)


def song_labels(values_by_song: Mapping[SongIdentity, Mapping[str, tuple[str, ...]]]) -> dict[SongIdentity, SongLabels]:
    """Labels per song from its tag values (``LABEL_TAGS``)."""
    out: dict[SongIdentity, SongLabels] = {}
    for song, values in values_by_song.items():

        def first(*names: str, values: Mapping[str, tuple[str, ...]] = values) -> str:
            return next((v for name in names for v in values.get(name, ()) if v), "")

        artist = first("artist", "album_artist", "albumartist")
        out[song] = SongLabels(
            genres=tuple(dict.fromkeys(v for v in values.get("genre", ()) if v)),
            artist_key=normalize_artist(artist) if artist else "",
            artist=artist,
            album=first("album"),
            album_artist=first("album_artist", "albumartist", "artist"),
            title=first("title"),
        )
    return out


def labels_by_position(
    index: SoundNeighbourIndex, labels: Mapping[SongIdentity, SongLabels]
) -> list[SongLabels | None]:
    """``labels`` aligned with the index's song positions (``None`` for a song with no tags read)."""
    return [labels.get(song) for song in index.songs]


def voters(
    index: SoundNeighbourIndex, position: int, labels_at: Sequence[SongLabels | None], k: int = VOTERS
) -> list[int]:
    """The first *k* of the song's nearest songs that carry a genre and are not by its artist."""
    own = labels_at[position]
    own_artist = own.artist_key if own is not None else ""
    chosen: list[int] = []
    for neighbour in index.neighbours[position]:
        other = labels_at[int(neighbour)]
        if other is None or not other.genres:
            continue
        if own_artist and other.artist_key == own_artist:
            continue
        chosen.append(int(neighbour))
        if len(chosen) == k:
            break
    return chosen


def _families_of(labels: SongLabels | None, family_of: Mapping[str, str]) -> set[str]:
    return {family_of.get(g, g) for g in labels.genres} if labels is not None else set()


def base_rates(labels_at: Sequence[SongLabels | None]) -> dict[str, float]:
    """Share of the genre-tagged songs in the index carrying each genre value."""
    tagged = [labels for labels in labels_at if labels is not None and labels.genres]
    counts: Counter[str] = Counter(g for labels in tagged for g in labels.genres)
    return {genre: n / len(tagged) for genre, n in counts.items()} if tagged else {}


def _spelling(value: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", value.casefold())


def telling_values(
    tallies: Sequence[tuple[Mapping[str, int], int]],
    base: Mapping[str, float],
    *,
    limit: int,
    exclude: Sequence[Callable[[str], bool]] | None = None,
) -> list[tuple[TellingValue, ...]]:
    """For each ``(votes per genre, voters)``, the genres above their expected count, most telling first.

    One vectorised binomial tail for every tally, so a whole family or the whole
    library scores in one pass. ``exclude[i]`` drops genres from tally *i*.
    """
    rows: list[tuple[int, str, int, int, float]] = []
    for i, (tally, n) in enumerate(tallies):
        skip = exclude[i] if exclude is not None else None
        for name, votes in tally.items():
            p = base.get(name, 0.0)
            if p <= 0.0 or votes <= n * p or (skip is not None and skip(name)):
                continue
            rows.append((i, name, votes, n, p))
    out: list[list[TellingValue]] = [[] for _ in tallies]
    if rows:
        votes_a = np.fromiter((r[2] for r in rows), dtype=np.int64, count=len(rows))
        n_a = np.fromiter((r[3] for r in rows), dtype=np.int64, count=len(rows))
        p_a = np.fromiter((r[4] for r in rows), dtype=np.float64, count=len(rows))
        surprise = np.minimum(-binom.logsf(votes_a - 1, n_a, p_a) / math.log(10), SURPRISE_CEILING)
        for (i, name, votes, n, p), score in zip(rows, surprise.tolist(), strict=True):
            out[i].append(TellingValue(name=name, votes=votes, voters=n, base=p, surprise=float(score)))
    return [tuple(sorted(values, key=lambda v: (-v.surprise, -v.votes, v.name))[:limit]) for values in out]


def small_values(
    index: SoundNeighbourIndex,
    labels_at: Sequence[SongLabels | None],
    all_labels: Mapping[SongIdentity, SongLabels],
    family_of: Mapping[str, str],
    *,
    base: Mapping[str, float],
    limit: int,
    offset: int = 0,
    k: int = VOTERS,
    include: Callable[[str], bool] | None = None,
) -> tuple[int, list[SmallValue]]:
    """Genre values with the fewest songs first (``(total values, page)``), each with its voters' values.

    Each value also lists its songs (up to ``SONGS_PER_SMALL_VALUE``) with what
    each song's own voters tell. ``include`` filters values before paging.
    """
    songs_with: dict[str, list[SongIdentity]] = {}
    for song, labels in all_labels.items():
        for genre in labels.genres:
            songs_with.setdefault(genre, []).append(song)
    ordered = sorted(
        (value for value in songs_with if include is None or include(value)),
        key=lambda value: (len(songs_with[value]), value.casefold()),
    )
    gathered: list[tuple[str, Counter[str], Counter[str], int]] = []
    song_rows: list[tuple[int, SongIdentity, Counter[str], int]] = []  # (value's page index, song, tally, voters)
    for at, value in enumerate(ordered[offset : offset + limit]):
        value_tally: Counter[str] = Counter()
        family_tally: Counter[str] = Counter()
        voter_count = 0
        members = sorted(
            songs_with[value],
            key=lambda song: (
                all_labels[song].artist.casefold(),
                all_labels[song].album.casefold(),
                all_labels[song].title.casefold(),
            ),
        )
        for rank, song in enumerate(members):
            position = index.position.get(song)
            song_tally: Counter[str] = Counter()
            song_voters = 0
            if position is not None:
                for voter in voters(index, position, labels_at, k):
                    voter_labels = labels_at[voter]
                    assert voter_labels is not None
                    song_voters += 1
                    song_tally.update(g for g in voter_labels.genres if g != value)
                    family_tally.update(_families_of(voter_labels, family_of))
            value_tally.update(song_tally)
            voter_count += song_voters
            if rank < SONGS_PER_SMALL_VALUE:
                song_rows.append((at, song, song_tally, song_voters))
        gathered.append((value, value_tally, family_tally, voter_count))
    told_values = telling_values([(tally, n) for _, tally, _, n in gathered], base, limit=5)
    told_songs = telling_values([(tally, n) for _, _, tally, n in song_rows], base, limit=4)
    members_of: list[list[SmallValueSong]] = [[] for _ in gathered]
    for (at, song, _tally, n), told in zip(song_rows, told_songs, strict=True):
        members_of[at].append(SmallValueSong(song=song, labels=all_labels[song], voters=n, telling=told))
    page = [
        SmallValue(
            value=value,
            family=family_of.get(value, value),
            songs=len(songs_with[value]),
            voters=voter_count,
            values=told,
            families=tuple(sorted(family_tally.items(), key=lambda item: (-item[1], item[0]))[:5]),
            members=tuple(members),
        )
        for (value, _tally, family_tally, voter_count), told, members in zip(
            gathered, told_values, members_of, strict=True
        )
    ]
    return len(ordered), page


def family_base_rates(labels_at: Sequence[SongLabels | None], family_of: Mapping[str, str]) -> dict[str, float]:
    """Share of the genre-tagged songs in the index carrying each family."""
    tagged = [labels for labels in labels_at if labels is not None and labels.genres]
    counts: Counter[str] = Counter(f for labels in tagged for f in _families_of(labels, family_of))
    return {family: n / len(tagged) for family, n in counts.items()} if tagged else {}


def _scarcity(rows: Sequence[tuple[int, int, float]]) -> list[float]:
    """``-log10 P(at most votes of voters)`` for each ``(votes, voters, base)``, in one vectorised pass."""
    if not rows:
        return []
    votes = np.fromiter((r[0] for r in rows), dtype=np.int64, count=len(rows))
    n = np.fromiter((r[1] for r in rows), dtype=np.int64, count=len(rows))
    p = np.fromiter((r[2] for r in rows), dtype=np.float64, count=len(rows))
    return [float(x) for x in np.minimum(-binom.logcdf(votes, n, p) / math.log(10), SURPRISE_CEILING)]


def read_library(
    index: SoundNeighbourIndex,
    labels_at: Sequence[SongLabels | None],
    family_of: Mapping[str, str],
    *,
    base: Mapping[str, float],
    k: int = VOTERS,
    per_song: int = SUGGESTIONS_PER_SONG,
    examples: int = EXAMPLES_PER_GENRE,
) -> LibraryReading:
    """Every song's genre fixes, from one vote per song.

    Remove: each family the song carries whose share among its voters is below
    the family's share of the library; every genre of the song in that family
    is a fix. Add: the ``per_song`` most telling genres its voters carry that it
    lacks (a respelling of one it has, "Hip Hop" next to "Hip-Hop", is a merge
    question, not a fix). Each genre also keeps its ``examples`` songs whose
    voters carry it most, one per artist (a song with no artist counts as its own).
    """
    family_base = family_base_rates(labels_at, family_of)
    positions: list[int] = []
    tallies: list[tuple[Counter[str], int]] = []
    excludes: list[Callable[[str], bool]] = []
    scarce: list[tuple[int, str, int, int, float]] = []  # (row, family, votes, voters, base)
    typical: dict[str, dict[str, tuple[int, int, int]]] = {}  # genre -> artist -> best (votes, -position, voters)
    for position, labels in enumerate(labels_at):
        if labels is None:
            continue
        chosen = voters(index, position, labels_at, k)
        if not chosen:
            continue
        n = len(chosen)
        tally: Counter[str] = Counter()
        family_tally: Counter[str] = Counter()
        for voter in chosen:
            voter_labels = labels_at[voter]
            if voter_labels is not None:
                tally.update(voter_labels.genres)
                family_tally.update(_families_of(voter_labels, family_of))
        row = len(positions)
        for family in sorted(_families_of(labels, family_of)):
            p = family_base.get(family, 0.0)
            if p > 0.0 and family_tally[family] < n * p:
                scarce.append((row, family, family_tally[family], n, p))
        artist = labels.artist_key or f"\x00{position}"
        for genre in labels.genres:
            best = typical.setdefault(genre, {})
            item = (tally[genre], -position, n)
            if item > best.get(artist, (-1, 0, 0)):
                best[artist] = item
        owned = {_spelling(g) for g in labels.genres}

        def skip(name: str, owned: set[str] = owned) -> bool:
            return _spelling(name) in owned

        positions.append(position)
        tallies.append((tally, n))
        excludes.append(skip)
    adds = telling_values(tallies, base, limit=per_song, exclude=excludes)
    told = telling_values(tallies, base, limit=4)
    removes: list[list[GenreFix]] = [[] for _ in positions]
    for (row, family, votes, n, p), surprise in zip(scarce, _scarcity([r[2:] for r in scarce]), strict=True):
        labels = labels_at[positions[row]]
        assert labels is not None
        removes[row].extend(
            GenreFix("remove", genre, family, votes, n, p, float(surprise))
            for genre in labels.genres
            if family_of.get(genre, genre) == family
        )
    songs: list[SongFixes] = []
    for row, position in enumerate(positions):
        fixes = removes[row] + [
            GenreFix("add", v.name, family_of.get(v.name, v.name), v.votes, v.voters, v.base, v.surprise)
            for v in adds[row]
        ]
        labels = labels_at[position]
        if fixes and labels is not None:
            fixes.sort(key=lambda f: (not unanimous(f.direction, f.votes, f.voters), -f.surprise, f.direction, f.genre))
            songs.append(SongFixes(index.songs[position], labels, tallies[row][1], told[row], tuple(fixes)))
    return LibraryReading(
        songs=tuple(songs),
        examples={
            genre: tuple((index.songs[-neg], votes, n) for votes, neg, n in heapq.nlargest(examples, best.values()))
            for genre, best in typical.items()
        },
    )


def group_fixes(
    songs: Sequence[SongFixes],
    songs_on_album: Mapping[tuple[str, str], int],
    include: Callable[[SongIdentity, GenreFix], bool] | None = None,
) -> list[AlbumFixes]:
    """*songs* grouped by album, strongest albums first; *include* drops single fixes (e.g. dismissed).

    A fix (direction and genre) that two or more of an album's songs have
    becomes one shared fix for those songs; each song keeps the fixes only it has.
    """
    by_album: dict[tuple[str, str], list[SongFixes]] = {}
    for entry in songs:
        fixes = entry.fixes if include is None else tuple(f for f in entry.fixes if include(entry.song, f))
        if not fixes:
            continue
        if len(fixes) != len(entry.fixes):
            entry = SongFixes(entry.song, entry.labels, entry.voters, entry.telling, fixes)
        by_album.setdefault((entry.labels.album, entry.labels.album_artist), []).append(entry)
    albums: list[AlbumFixes] = []
    for key, entries in by_album.items():
        per_fix: dict[tuple[str, str], list[tuple[SongIdentity, GenreFix]]] = {}
        for entry in entries:
            for fix in entry.fixes:
                per_fix.setdefault((fix.direction, fix.genre), []).append((entry.song, fix))
        shared = sorted(
            (
                SharedFix(
                    direction=fixes[0][1].direction,
                    genre=fixes[0][1].genre,
                    family=fixes[0][1].family,
                    songs=tuple(song for song, _ in fixes),
                    votes=sum(f.votes for _, f in fixes),
                    voters=sum(f.voters for _, f in fixes),
                    base=fixes[0][1].base,
                    strength=float(sum(f.surprise for _, f in fixes)) / len(fixes),
                )
                for fixes in per_fix.values()
                if len(fixes) > 1
            ),
            key=lambda f: (
                not unanimous(f.direction, f.votes, f.voters, len(f.songs)),
                -f.strength,
                f.direction,
                f.genre,
            ),
        )
        taken = {(f.direction, f.genre) for f in shared}
        listed = [
            SongFixes(
                e.song, e.labels, e.voters, e.telling, tuple(f for f in e.fixes if (f.direction, f.genre) not in taken)
            )
            for e in entries
        ]
        strongest = [f.strength for f in shared] + [f.surprise for e in listed for f in e.fixes]

        def song_rank(e: SongFixes) -> tuple[bool, float, str]:
            first = e.fixes[0] if e.fixes else None  # fixes are unanimous-first, then strongest
            ok = first is not None and unanimous(first.direction, first.votes, first.voters)
            return (not ok, -(first.surprise if first else 0.0), e.labels.title)

        listed.sort(key=song_rank)
        albums.append(
            AlbumFixes(
                album=key[0],
                album_artist=key[1],
                songs_on_album=songs_on_album.get(key, len(entries)),
                strength=max(strongest),
                unanimous=any(unanimous(f.direction, f.votes, f.voters, len(f.songs)) for f in shared)
                or any(unanimous(f.direction, f.votes, f.voters) for e in listed for f in e.fixes),
                shared=tuple(shared),
                songs=tuple(listed),
            )
        )
    albums.sort(key=lambda a: (not a.unanimous, -a.strength, a.album_artist, a.album))
    return albums
