"""Tests for GenreSoundFacade's tag cache: every song's tags are read again only when they changed."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import numpy as np

import nomarr.facades.genre_sound as genre_sound_facade
from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
from nomarr.components.tagging.genre_wiki_comp import GenreWiki, GenreWikiUnavailableError
from nomarr.facades.genre_sound import GenreSoundFacade, keep_key
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.helpers.song_locator_codec import encode_song_locator

if TYPE_CHECKING:
    import pytest

_SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c"), normalized_path="a.flac"
)


class _Library:
    def __init__(self) -> None:
        self.signature = (1, 100)
        self.reads = 0

    def tag_values_by_song_signature(self, names: Any) -> tuple[int, int]:
        return self.signature

    def list_tag_values_by_song(self, names: Any) -> dict[SongIdentity, dict[str, tuple[str, ...]]]:
        self.reads += 1
        return {_SONG: {"genre": ("Rock",), "artist": ("A",)}}


class _Config:
    def __init__(self) -> None:
        self.families = "Rock: rock"

    def get(self, key: str, default: Any = None) -> Any:
        return self.families if key == "pp_genre_families" else default


def _facade() -> tuple[GenreSoundFacade, _Library, _Config]:
    library, config = _Library(), _Config()
    facade = GenreSoundFacade(SimpleNamespace(library=library), SimpleNamespace(), config)  # type: ignore[arg-type]
    return facade, library, config


def test_unchanged_tags_are_not_read_again() -> None:
    # Spec: the sound check answers in about a second; reading every song's tags
    # takes seconds, so repeated calls reuse the last read while tags are unchanged.
    facade, library, _config = _facade()
    facade.families()
    facade.families()
    assert library.reads == 1


def test_changed_tags_are_read_again() -> None:
    # Spec: after a Curate edit (rename, merge, remove) the check shows the new tags.
    facade, library, _config = _facade()
    facade.families()
    library.signature = (1, 101)
    facade.families()
    assert library.reads == 2


def test_changed_family_setting_regroups() -> None:
    # Spec: families come from pp_genre_families; editing the setting changes the grouping.
    facade, library, config = _facade()
    facade.families()
    config.families = "Guitar: rock"
    assert facade.families() == [{"family": "Guitar", "songs": 1}]
    assert library.reads == 2


class _App:
    def __init__(self) -> None:
        self.kept: list[str] = []

    def get_sound_check_kept(self) -> list[str]:
        return list(self.kept)

    def set_sound_check_kept(self, keys: list[str]) -> None:
        self.kept = list(keys)


def test_keep_stores_results_and_lists_them_again() -> None:
    # Spec: "keep" stops a result being listed and can be undone.
    app = _App()
    facade = GenreSoundFacade(SimpleNamespace(app=app), SimpleNamespace(), _Config())  # type: ignore[arg-type]

    assert facade.keep("family", "Rock", ["nom1.a", "nom1.b"], kept=True) == 2
    assert facade.keep("family", "Rock", ["nom1.a"], kept=True) == 0  # already kept
    assert sorted(app.kept) == sorted([keep_key("family", "Rock", "nom1.a"), keep_key("family", "Rock", "nom1.b")])

    assert facade.keep("family", "Rock", ["nom1.a"], kept=False) == 1
    assert app.kept == [keep_key("family", "Rock", "nom1.b")]


def test_keep_a_small_genre_value_as_a_whole() -> None:
    # Spec: a small genre someone decides is fine is kept as a value, not per song, so it leaves
    # the small-genres list and can be listed again.
    app = _App()
    facade = GenreSoundFacade(SimpleNamespace(app=app), SimpleNamespace(), _Config())  # type: ignore[arg-type]

    assert facade.keep("value", "Artcore", [], kept=True) == 1
    assert app.kept == [keep_key("value", "Artcore", "")]
    assert facade.keep("value", "Artcore", ["nom1.ignored"], kept=False) == 1
    assert app.kept == []


# ── suggestions, dismiss, about ─────────────────────────────────

_LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
_GENRES = [("Rock", "Rockabilly"), ("Rock", "Rockabilly"), ("Rock",), ("Rock",), ("Rock",), ("Techno",), ("Techno",)]
_ARTISTS = ["A", "A", "B", "C", "D", "E", "F"]
_ALBUMS = ["Off", "Off", "Fine", "C1", "D1", "E1", "F1"]


def _s(i: int) -> SongIdentity:
    return SongIdentity(library=_LIB, normalized_path=f"{i}.flac")


class _TaggedLibrary:
    def tag_values_by_song_signature(self, names: Any) -> tuple[int, int]:
        return (7, 1)

    def list_tag_values_by_song(self, names: Any) -> dict[SongIdentity, dict[str, tuple[str, ...]]]:
        return {
            _s(i): {"genre": _GENRES[i], "artist": (_ARTISTS[i],), "album": (_ALBUMS[i],), "title": (f"t{i}",)}
            for i in range(7)
        }


class _WikiApp(_App):
    def __init__(self) -> None:
        super().__init__()
        self.wiki: dict[str, dict[str, Any]] = {}

    def get_genre_wiki(self, genre: str) -> dict[str, Any] | None:
        return self.wiki.get(genre.casefold())

    def set_genre_wiki(self, genre: str, answer: dict[str, Any]) -> None:
        self.wiki[genre.casefold()] = answer


def _sound_facade() -> tuple[GenreSoundFacade, _WikiApp]:
    index = SoundNeighbourIndex(
        backbone="effnet",
        songs=tuple(_s(i) for i in range(7)),
        neighbours=np.array([[5, 6], [5, 6], [3, 4], [4, 2], [3, 2], [6, 0], [5, 1]], dtype=np.int32),
        similarity=np.zeros((7, 2), dtype=np.float16),
        signature=ColdVectorSignature(count=7, last_updated_ms=0),
        built_at_ms=0,
    )
    app = _WikiApp()
    db = SimpleNamespace(library=_TaggedLibrary(), app=app)
    neighbours = SimpleNamespace(ensure_fresh=lambda: index)
    return GenreSoundFacade(db, neighbours, SimpleNamespace(get=lambda _key, default=None: default)), app  # type: ignore[arg-type]


def _listed(page: Any) -> set[tuple[str, str, tuple[str, ...]]]:
    out = {(f["direction"], f["genre"], tuple(f["song_ids"])) for a in page["albums"] for f in a["shared"]}
    out |= {
        (f["direction"], f["genre"], tuple(f["song_ids"]))
        for a in page["albums"]
        for s in a["songs"]
        for f in s["fixes"]
    }
    return out


def test_suggestions_list_adds_and_removes_and_filter_by_direction_and_family() -> None:
    # Spec: one list holds genres to remove and genres to add; the direction and family
    # filters narrow it (they replace the old "Does it sound like" family gate).
    facade, _app = _sound_facade()
    a1, a2 = encode_song_locator(_s(0)), encode_song_locator(_s(1))

    both = _listed(facade.suggestions(limit=50))  # type: ignore[arg-type]
    removes = _listed(facade.suggestions(limit=50, direction="remove"))  # type: ignore[arg-type]
    rock_only = _listed(facade.suggestions(limit=50, family="Electronic"))  # type: ignore[arg-type]

    assert ("remove", "Rockabilly", (a1, a2)) in both
    assert ("add", "Techno", (a1, a2)) in both
    assert {d for d, _g, _ids in removes} == {"remove"}
    assert {g for _d, g, _ids in rock_only} == {"Techno"}


def test_dismissed_fix_leaves_the_list_and_can_be_listed_again() -> None:
    # Spec: [x] stops a suggestion for that song or album, the dismissed view lists it, and
    # undo brings it back; an old per-family keep still hides the family's removals.
    facade, app = _sound_facade()
    a1, a2 = encode_song_locator(_s(0)), encode_song_locator(_s(1))

    assert facade.dismiss("remove", "Rockabilly", [a1, a2], dismissed=True) == 2
    listed = _listed(facade.suggestions(limit=50))  # type: ignore[arg-type]
    page = facade.suggestions(limit=50, dismissed=True)
    assert page is not None
    assert not any((d, g) == ("remove", "Rockabilly") for d, g, _ids in listed)
    assert _listed(page) == {("remove", "Rockabilly", (a1, a2))}
    assert page["dismissed"] == 2

    assert facade.dismiss("remove", "Rockabilly", [a1, a2], dismissed=False) == 2
    assert ("remove", "Rockabilly", (a1, a2)) in _listed(facade.suggestions(limit=50))  # type: ignore[arg-type]

    app.kept = [keep_key("family", "Rock", a1), keep_key("family", "Rock", a2)]
    assert not any(d == "remove" for d, _g, _ids in _listed(facade.suggestions(limit=50)))  # type: ignore[arg-type]
    assert facade.dismiss("remove", "Rock", [a1, a2], dismissed=False) == 2  # drops the old family keeps
    assert app.kept == []


def test_about_caches_wikipedia_and_retries_an_unreachable_one(monkeypatch: pytest.MonkeyPatch) -> None:
    # Spec: the (i) popover explains a genre from Wikipedia, fetched once and cached; when
    # Wikipedia is unreachable it says so and asks again later instead of caching "no article".
    facade, app = _sound_facade()
    calls: list[str] = []

    def unreachable(name: str) -> None:
        calls.append(name)
        raise GenreWikiUnavailableError("429")

    monkeypatch.setattr(genre_sound_facade, "fetch_genre_wiki", unreachable)
    assert facade.about("Rockabilly")["wiki_state"] == "unavailable"
    assert app.wiki["rockabilly"]["state"] == "unavailable"

    app.wiki["rockabilly"]["fetched_ms"] -= 11 * 60_000  # ten minutes later it is asked again
    found = GenreWiki(title="Rockabilly", description="Early style of rock and roll music", extract="…", url="u")

    def reachable(name: str) -> GenreWiki:
        calls.append(name)
        return found

    monkeypatch.setattr(genre_sound_facade, "fetch_genre_wiki", reachable)
    about = facade.about("Rockabilly")
    facade.about("Rockabilly")

    assert calls == ["Rockabilly", "Rockabilly"]  # the article is cached after the second ask
    assert about["wiki_state"] == "found"
    assert about["wiki"] is not None and about["wiki"]["description"] == "Early style of rock and roll music"
    assert (about["family"], about["songs"]) == ("Rock", 2)
    assert [e["file_id"] for e in about["examples"]] == [encode_song_locator(_s(0)), encode_song_locator(_s(1))]


class _CountingLibrary(_TaggedLibrary):
    def __init__(self) -> None:
        self.reads = 0

    def list_tag_values_by_song(self, names: Any) -> dict[SongIdentity, dict[str, tuple[str, ...]]]:
        self.reads += 1
        return super().list_tag_values_by_song(names)


def _preloaded(*, stale: bool) -> tuple[GenreSoundFacade, _CountingLibrary]:
    import threading

    facade, _app = _sound_facade()
    index = facade._neighbours.ensure_fresh()  # type: ignore[attr-defined]
    library = _CountingLibrary()
    facade._db = SimpleNamespace(library=library, app=_WikiApp())  # type: ignore[assignment]
    facade._neighbours = SimpleNamespace(  # type: ignore[assignment]
        get=lambda: index, is_stale=lambda _index: stale, ensure_fresh=lambda: index
    )
    facade.preload()
    for thread in threading.enumerate():
        if thread.name == "genre-sound-preload":
            thread.join(timeout=10)
    return facade, library


def test_preload_reads_the_library_once_before_the_first_open() -> None:
    # Spec: the first open of the Genres check took 7-10 s (measured 2026-12-20); the app reads
    # the library in the background at start, so opening the tab answers from that reading.
    facade, library = _preloaded(stale=False)
    assert library.reads == 1
    assert facade._reading is not None

    facade.suggestions(limit=50)
    assert library.reads == 1


def test_preload_skips_a_stale_index() -> None:
    # Spec: preloading never reads against an out-of-date index (and never starts a build).
    facade, library = _preloaded(stale=True)
    assert library.reads == 0
    assert facade._reading is None
