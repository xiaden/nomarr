"""Wire shapes for the genre sound check (Curate): votes of each song's nearest songs by sound."""

from __future__ import annotations

from typing import Literal, TypedDict

WikiState = Literal["found", "none", "unavailable"]


class DismissCounts(TypedDict):
    """Songs a dismiss (or un-dismiss) changed, and those already in the asked state."""

    changed_songs: int
    unchanged_songs: int


class KeepCounts(TypedDict):
    """Tags (genre values) a keep (or un-keep) changed, and those already in the asked state."""

    changed_tags: int
    unchanged_tags: int


class VoteCount(TypedDict):
    """How many voters carry one genre value or family."""

    name: str
    votes: int


class TellingVote(TypedDict):
    """A genre among the voters, scored against how common it is in the library."""

    name: str
    votes: int
    voters: int
    base: float  # share of genre-tagged songs carrying it
    surprise: float  # -log10 chance that many random songs would carry it


class SoundIndexStatus(TypedDict):
    """Whether the sound neighbour index can answer, and its build's progress."""

    ready: bool
    stale: bool
    songs: int | None
    built_at_ms: int | None
    building: bool
    done: int
    total: int
    error: str | None


class FamilySummary(TypedDict):
    """A genre family and how many songs carry it."""

    family: str
    songs: int


class SmallGenreSong(TypedDict):
    """A song carrying a small genre value, and what its own sound-alikes tell."""

    file_id: str  # opaque nom1 locator token
    title: str
    artist: str
    album: str
    genres: list[str]
    voters: int  # 0 when the song is not analysed yet
    telling: list[TellingVote]


class SmallGenreValue(TypedDict):
    """A genre value with few songs and what its songs' sound-alikes carry instead."""

    value: str
    family: str
    songs: int
    voters: int
    values: list[TellingVote]
    families: list[VoteCount]
    members: list[SmallGenreSong]  # up to the first 50 songs, by artist, album, title


class SmallGenreValues(TypedDict):
    """A page of genre values, fewest songs first."""

    total: int
    kept: int  # values someone chose to keep
    values: list[SmallGenreValue]


class GenreFixView(TypedDict):
    """One suggested genre change for one or more songs, with the vote behind it."""

    direction: Literal["add", "remove"]
    genre: str
    family: str
    song_ids: list[str]  # opaque nom1 locator tokens it applies to
    votes: int  # remove: voters carrying the genre's family; add: voters carrying the genre
    voters: int
    base: float  # library share of the family (remove) or genre (add)
    strength: float  # mean over its songs of -log10 chance of so few (remove) or so many (add)


class SongGenreFixes(TypedDict):
    """A song, what its sound-alikes tell, and the fixes only it has."""

    file_id: str
    title: str
    artist: str
    genres: list[str]
    voters: int
    telling: list[TellingVote]
    fixes: list[GenreFixView]


class AlbumGenreFixes(TypedDict):
    """An album's suggested genre changes: those its songs share, then each song's own."""

    album: str
    album_artist: str
    songs_on_album: int
    strength: float
    shared: list[GenreFixView]
    songs: list[SongGenreFixes]


class GenreFixes(TypedDict):
    """A page of albums with suggested genre changes, strongest first."""

    total_albums: int
    dismissed: int  # fixes someone said not to suggest (in the current filter)
    albums: list[AlbumGenreFixes]


class GenreExample(TypedDict):
    """One of the songs most typical of a genre: most of its sound-alikes carry it too."""

    file_id: str
    title: str
    artist: str
    album: str
    votes: int
    voters: int


class GenreWikiView(TypedDict):
    """A genre's Wikipedia article."""

    title: str
    description: str
    extract: str
    url: str


class GenreAbout(TypedDict):
    """What a genre is: Wikipedia's account, its family, the genres it goes with, and typical songs."""

    genre: str
    family: str
    songs: int  # songs in the library carrying it
    wiki: GenreWikiView | None
    wiki_state: WikiState  # "none": no article; "unavailable": Wikipedia could not be reached
    often_with: list[TellingVote]  # genres on the same songs more often than chance
    examples: list[GenreExample]
