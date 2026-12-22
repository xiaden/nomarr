"""Genre sound check (Curate): do songs sound like the genre they are tagged with?

Reads every song's genre/artist/album/title tags (one query) and answers from
the sound neighbour index (``SoundNeighbourService``). When the index is
missing or out of date a rebuild starts in the background; an out-of-date
index keeps answering meanwhile, a missing one answers nothing yet.

Suggestions someone dismissed (a genre that is right on a song whatever its
sound-alikes say; a genre that doesn't fit it) are stored by key and left out
of the lists; the "dismissed" view lists only them, so they can be brought back.

What a genre is comes from Wikipedia (``genre_wiki_comp``), cached in the
database: an article for 90 days, "no article" for 30, an unreachable
Wikipedia for 10 minutes.
"""

from __future__ import annotations

import logging
import threading
from collections import Counter
from typing import TYPE_CHECKING, Any, Literal

from nomarr.components.navidrome.genre_family_comp import assign_families, parse_families
from nomarr.components.tagging.genre_sound_comp import (
    LABEL_TAGS,
    AlbumFixes,
    GenreFix,
    LibraryReading,
    SharedFix,
    SongLabels,
    TellingValue,
    base_rates,
    group_fixes,
    labels_by_position,
    read_library,
    small_values,
    song_labels,
    telling_values,
)
from nomarr.components.tagging.genre_wiki_comp import GenreWikiUnavailableError, fetch_genre_wiki
from nomarr.helpers.constants.genre_families import DEFAULT_GENRE_FAMILIES
from nomarr.helpers.constants.genre_sound import WIKI_UNREACHABLE_RETRY_MS
from nomarr.helpers.dto.genre_sound_dto import (
    AlbumGenreFixes,
    DismissCounts,
    FamilySummary,
    GenreAbout,
    GenreExample,
    GenreFixes,
    GenreFixView,
    GenreWikiView,
    KeepCounts,
    SmallGenreSong,
    SmallGenreValue,
    SmallGenreValues,
    SongGenreFixes,
    SoundIndexStatus,
    TellingVote,
    VoteCount,
    WikiState,
)
from nomarr.helpers.memory_helper import return_freed_memory
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Iterable

    from nomarr.components.ml.vectors.ml_sound_neighbour_comp import SoundNeighbourIndex
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.config_svc import ConfigService
    from nomarr.services.sound_neighbour_svc import SoundNeighbourService

logger = logging.getLogger(__name__)

KeepKind = Literal["family", "genre", "value", "keep_on"]
"""What a kept result is about.

``genre``: a genre not to suggest adding to a song. ``keep_on``: a genre that is
right on a song (not to suggest removing). ``value``: a small genre value kept
as it is. ``family``: a song kept in a whole family (from the old per-family
check; still honoured for every genre of that family on the song).
"""

Direction = Literal["add", "remove"]
Filter = Literal["both", "add", "remove"]

_DAY_MS = 86_400_000
_WIKI_FRESH_MS: dict[WikiState, int] = {
    "found": 90 * _DAY_MS,
    "none": 30 * _DAY_MS,
    "unavailable": WIKI_UNREACHABLE_RETRY_MS,
}
_OFTEN_WITH = 6
_GROUPINGS_KEPT = 8  # filter and dismissed views kept per reading
# Once a reading exists, requests answer from it and changed tags are picked up in the
# background: a whole-library rebuild takes 25-77 s (production, 2026-12-21), and a format
# conversion renames files every few seconds. A request looks for changes at most every
# _CHECK_EVERY_MS; while tags keep changing, rebuilds start at most every _REBUILD_EVERY_MS.
_CHECK_EVERY_MS = 30_000
_REBUILD_EVERY_MS = 5 * 60_000

_SEP = "\x1f"


def keep_key(kind: KeepKind, subject: str, song_id: str) -> str:
    """Storage key of one kept result (*song_id* is the opaque nom1 locator token)."""
    return f"{kind}{_SEP}{subject}{_SEP}{song_id}"


def _votes(pairs: tuple[tuple[str, int], ...]) -> list[VoteCount]:
    return [VoteCount(name=name, votes=votes) for name, votes in pairs]


def _telling(values: Iterable[TellingValue]) -> list[TellingVote]:
    return [
        TellingVote(name=v.name, votes=v.votes, voters=v.voters, base=v.base, surprise=round(v.surprise, 2))
        for v in values
    ]


class GenreSoundFacade:
    """Checks genre tags against the votes of each song's nearest songs by sound."""

    def __init__(self, db: Database, neighbours: SoundNeighbourService, config_service: ConfigService) -> None:
        self._db = db
        self._neighbours = neighbours
        self._config = config_service
        # Reading and grouping every song's tags, and scoring the whole library,
        # take seconds; keep the last answers. A changed family setting is read
        # again at once; changed tags or a rebuilt index are picked up in the
        # background (``_refresh``) while requests keep answering.
        self._lock = threading.Lock()
        self._labels_key: tuple[tuple[int, int], str] | None = None
        self._labels_value: tuple[dict[SongIdentity, SongLabels], dict[str, str]] | None = None
        self._derived_key: tuple[tuple[tuple[int, int], str] | None, int] | None = None
        self._derived_index: SoundNeighbourIndex | None = None  # the index the derived answers are aligned to
        self._positions: list[SongLabels | None] = []
        self._base: dict[str, float] = {}
        self._reading: LibraryReading | None = None
        self._album_sizes: dict[tuple[str, str], int] = {}
        # Paging, filters and dismissals re-ask the same reading: keep its locator tokens
        # and the last grouping (1.9 s a page on the production library, 2026-12-20).
        # Tokens are keyed by object id: the reading holds every locator it hands out, and
        # hashing the nested identity dataclasses cost more than the lookups saved.
        self._tokens: tuple[LibraryReading | None, dict[int, str]] = (None, {})
        self._grouped: tuple[LibraryReading | None, dict[tuple[Any, ...], tuple[list[AlbumFixes], int]]] = (None, {})
        self._grouped_lock = threading.Lock()
        self._keep_lock = threading.Lock()
        self._built_ms = 0
        self._checked_ms = 0
        self._refreshing = False
        self._check_every_ms = _CHECK_EVERY_MS
        self._rebuild_every_ms = _REBUILD_EVERY_MS

    def status(self) -> SoundIndexStatus:
        """The index's state; never starts a build."""
        raw = self._neighbours.status()
        build = raw["build"]
        return SoundIndexStatus(
            ready=raw["ready"],
            stale=raw["stale"],
            songs=raw["songs"],
            built_at_ms=raw["built_at_ms"],
            building=build["running"],
            done=build["done"],
            total=build["total"],
            error=build["error"],
        )

    def rebuild(self) -> bool:
        """Start building the index now; False if a build is already running."""
        return self._neighbours.start_build()

    def preload(self) -> None:
        """Read the library in the background, so the first open of the Genres check is quick.

        The first read takes seconds (7-10 s measured cold, 2026-12-20). Only an existing,
        current index is read; this never starts a build.
        """

        def read() -> None:
            try:
                index = self._neighbours.get()
                if index is not None and not self._neighbours.is_stale(index):
                    self._read(index)
            except Exception:  # a background convenience: never take the app down
                logger.warning("[genre-sound] Preloading the genre reading failed", exc_info=True)

        threading.Thread(target=read, name="genre-sound-preload", daemon=True).start()

    # ── cached derivations ───────────────────────────────────────

    def _labels(self) -> tuple[dict[SongIdentity, SongLabels], dict[str, str]]:
        with self._lock:
            return self._labels_locked()

    def _setting(self) -> str:
        return str(self._config.get("pp_genre_families", DEFAULT_GENRE_FAMILIES))

    def _read_labels(self, setting: str) -> tuple[dict[SongIdentity, SongLabels], dict[str, str]]:
        labels = song_labels(self._db.library.list_tag_values_by_song(LABEL_TAGS))
        family_of = assign_families(
            {song: set(lab.genres) for song, lab in labels.items() if lab.genres},
            {song: 1.0 for song, lab in labels.items() if lab.genres},
            parse_families(setting),
        )
        return labels, family_of

    def _labels_locked(self) -> tuple[dict[SongIdentity, SongLabels], dict[str, str]]:
        """The labels to answer with: the last read, or a new read when there is none or the families changed."""
        setting = self._setting()
        if self._labels_value is not None and self._labels_key is not None and self._labels_key[1] == setting:
            self._schedule_refresh()
            return self._labels_value
        # Drop the old answers first: building beside them held two copies (peak ~980 MB
        # against ~790 MB cold, measured 2026-12-20).
        self._labels_key = self._labels_value = self._derived_key = self._derived_index = self._reading = None
        self._positions = []
        key = (self._db.library.tag_values_by_song_signature(LABEL_TAGS), setting)
        self._labels_key, self._labels_value = key, self._read_labels(setting)
        self._built_ms = self._checked_ms = now_ms().value
        return_freed_memory()
        return self._labels_value

    def _derive_locked(self, index: SoundNeighbourIndex) -> tuple[dict[SongIdentity, SongLabels], dict[str, str]]:
        """The labels, with the answers derived from them and *index* when the labels are new.

        Answers already derived stay aligned to the index they were derived from
        (``_derived_index``); a newer index is picked up by ``_refresh``.
        """
        labels, family_of = self._labels_locked()
        if self._derived_key is None or self._derived_key[0] != self._labels_key:
            self._derived_key = (self._labels_key, index.built_at_ms)
            self._derived_index = index
            self._positions = labels_by_position(index, labels)
            self._base = base_rates(self._positions)
            self._reading = None
            self._album_sizes = dict(Counter((lab.album, lab.album_artist) for lab in labels.values()))
        return labels, family_of

    def _schedule_refresh(self) -> None:
        """Look for changed tags or a newer index in the background, at most every ``_check_every_ms``."""
        now = now_ms().value
        if self._refreshing or now - self._checked_ms < self._check_every_ms:
            return
        self._checked_ms, self._refreshing = now, True
        threading.Thread(target=self._refresh, name="genre-sound-refresh", daemon=True).start()

    def _refresh(self) -> None:
        """Rebuild beside the answers in use and swap them in, so requests never wait for a rebuild."""
        try:
            setting = self._setting()
            key = (self._db.library.tag_values_by_song_signature(LABEL_TAGS), setting)
            index = self._neighbours.ensure_fresh()
            with self._lock:
                current = self._derived_index
                unchanged = key == self._labels_key and (
                    index is None or (current is not None and current.built_at_ms == index.built_at_ms)
                )
                if unchanged or now_ms().value - self._built_ms < self._rebuild_every_ms:
                    return
                with_reading = self._reading is not None
            labels, family_of = self._read_labels(setting)
            positions = labels_by_position(index, labels) if index is not None else []
            base = base_rates(positions) if index is not None else {}
            reading = (
                read_library(index, positions, family_of, base=base) if index is not None and with_reading else None
            )
            sizes = dict(Counter((lab.album, lab.album_artist) for lab in labels.values()))
            with self._lock:
                if self._labels_key is None or self._labels_key[1] != setting:
                    return  # the families changed meanwhile and a request has read them again
                self._labels_key, self._labels_value = key, (labels, family_of)
                self._derived_key = (key, index.built_at_ms) if index is not None else None
                self._derived_index, self._positions, self._base = index, positions, base
                self._reading, self._album_sizes = reading, sizes
                self._built_ms = now_ms().value
            return_freed_memory()
        except Exception:  # a background refresh: the last answers keep serving
            logger.warning("[genre-sound] Refreshing the genre reading failed", exc_info=True)
        finally:
            with self._lock:
                self._refreshing = False

    def _index(self) -> SoundNeighbourIndex | None:
        return self._neighbours.ensure_fresh()

    # ── kept results ─────────────────────────────────────────────

    def _kept(self) -> set[str]:
        return set(self._db.app.get_sound_check_kept())

    def _set_kept(self, kind: KeepKind, subject: str, song_ids: list[str], *, kept: bool) -> set[str]:
        """Mark results as kept (``kept=True``) or list them again; returns the song ids whose state changed.

        ``kind`` "value" keeps the genre value *subject* itself; *song_ids* is ignored
        and the one result is addressed by the empty song id.
        """
        with self._keep_lock:
            stored = self._db.app.get_sound_check_kept()
            present = set(stored)
            # A kept genre value is the whole value, not some of its songs.
            by_key = {keep_key(kind, subject, song_id): song_id for song_id in (song_ids if kind != "value" else [""])}
            if kept:
                new = sorted(set(by_key) - present)
                updated = stored + new
                changed = {by_key[key] for key in new}
            else:
                updated = [key for key in stored if key not in by_key]
                changed = {by_key[key] for key in set(stored) & set(by_key)}
            if changed:
                self._db.app.set_sound_check_kept(updated)
            return changed

    def keep_value(self, subject: str, *, kept: bool) -> KeepCounts:
        """Keep the genre value *subject* out of the small-genres list (``kept=True``), or list it again."""
        changed = len(self._set_kept("value", subject, [], kept=kept))
        return KeepCounts(changed_tags=changed, unchanged_tags=1 - changed)

    def dismiss(self, direction: Direction, genre: str, song_ids: list[str], *, dismissed: bool) -> DismissCounts:
        """Stop suggesting a fix for *song_ids* (``dismissed=True``) or suggest it again.

        Suggesting a removal again also drops an old per-family keep of those songs.
        A song already in the asked state is counted as unchanged (left alone).
        """
        requested = list(dict.fromkeys(song_ids))
        if direction == "add":
            changed = self._set_kept("genre", genre, requested, kept=dismissed)
        else:
            changed = self._set_kept("keep_on", genre, requested, kept=dismissed)
            if not dismissed:
                _labels, family_of = self._labels()
                changed |= self._set_kept("family", family_of.get(genre, genre), requested, kept=False)
        return DismissCounts(changed_songs=len(changed), unchanged_songs=len(requested) - len(changed))

    # ── readings ─────────────────────────────────────────────────

    def families(self) -> list[FamilySummary]:
        """Every genre family with its song count, most songs first."""
        labels, family_of = self._labels()
        counts: dict[str, int] = {}
        for song_labels_ in labels.values():
            for family in {family_of.get(g, g) for g in song_labels_.genres}:
                counts[family] = counts.get(family, 0) + 1
        return [
            FamilySummary(family=f, songs=n) for f, n in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ]

    def _read(self, index: SoundNeighbourIndex) -> tuple[LibraryReading, dict[tuple[str, str], int]]:
        with self._lock:
            _labels, family_of = self._derive_locked(index)
            if self._reading is None:
                derived_index = self._derived_index
                assert derived_index is not None  # set by _derive_locked
                self._reading = read_library(derived_index, self._positions, family_of, base=self._base)
                # The read's transient lists are several times what it keeps (474 MB peak for
                # ~110 MB kept); hand the rest back instead of holding it in the heap.
                return_freed_memory()
            return self._reading, self._album_sizes

    def suggestions(
        self,
        *,
        limit: int,
        offset: int = 0,
        direction: Filter = "both",
        family: str | None = None,
        dismissed: bool = False,
    ) -> GenreFixes | None:
        """Albums with genres to add or remove, strongest first; ``None`` while no index exists.

        ``direction`` and ``family`` narrow the list; ``dismissed=True`` lists only
        the fixes someone said not to suggest.
        """
        index = self._index()
        if index is None:
            return None
        reading, sizes = self._read(index)
        kept = self._kept()
        if self._tokens[0] is not reading:
            self._tokens = (reading, {})
        tokens = self._tokens[1]

        def token(song: SongIdentity) -> str:
            found = tokens.get(id(song))
            if found is None:
                found = tokens[id(song)] = encode_song_locator(song)
            return found

        def is_dismissed(song: SongIdentity, fix: GenreFix) -> bool:
            if not kept:
                return False
            if fix.direction == "add":
                return keep_key("genre", fix.genre, token(song)) in kept
            return (
                keep_key("keep_on", fix.genre, token(song)) in kept
                or keep_key("family", fix.family, token(song)) in kept
            )

        dismissed_count = 0

        def include(song: SongIdentity, fix: GenreFix) -> bool:
            nonlocal dismissed_count
            if direction != "both" and fix.direction != direction:
                return False
            if family and fix.family != family:
                return False
            off = is_dismissed(song, fix)
            dismissed_count += off
            return off == dismissed

        if self._grouped[0] is not reading:
            self._grouped = (reading, {})
        groupings = self._grouped[1]
        grouping = (frozenset(kept), direction, family, dismissed)
        cached = groupings.get(grouping)
        if cached is not None:
            albums, dismissed_count = cached
        else:
            albums = group_fixes(reading.songs, sizes, include)
            with self._grouped_lock:
                while len(groupings) >= _GROUPINGS_KEPT:
                    del groupings[next(iter(groupings))]  # oldest first
                groupings[grouping] = (albums, dismissed_count)

        page = albums[offset : offset + limit]
        # The reading can be minutes old (see _refresh): check this page's songs against their
        # tags now, so a fix already made, or a song renamed since, is not offered again.
        live = self._live_genres(
            list(
                dict.fromkeys(
                    [entry.song for album in page for entry in album.songs]
                    + [song for album in page for fix in album.shared for song in fix.songs]
                )
            )
        )

        def applies(song: SongIdentity, fix: GenreFix | SharedFix) -> bool:
            genres = live.get(song)
            if genres is None:
                return False
            return (fix.genre in genres) == (fix.direction == "remove")

        def shared_view(fix: SharedFix, songs: list[SongIdentity]) -> GenreFixView:
            return GenreFixView(
                direction=fix.direction,
                genre=fix.genre,
                family=fix.family,
                song_ids=[token(song) for song in songs],
                votes=fix.votes,
                voters=fix.voters,
                base=fix.base,
                strength=round(fix.strength, 2),
            )

        def song_view(song: SongIdentity, fix: GenreFix) -> GenreFixView:
            return GenreFixView(
                direction=fix.direction,
                genre=fix.genre,
                family=fix.family,
                song_ids=[token(song)],
                votes=fix.votes,
                voters=fix.voters,
                base=fix.base,
                strength=round(fix.surprise, 2),
            )

        def album_view(album: AlbumFixes) -> AlbumGenreFixes | None:
            shared: list[GenreFixView] = []
            in_shared: set[SongIdentity] = set()
            for fix in album.shared:
                songs = [song for song in fix.songs if applies(song, fix)]
                if songs:
                    shared.append(shared_view(fix, songs))
                    in_shared.update(songs)
            entries: list[SongGenreFixes] = []
            for entry in album.songs:
                genres = live.get(entry.song)
                fixes = [fix for fix in entry.fixes if applies(entry.song, fix)]
                if genres is None or not (fixes or entry.song in in_shared):
                    continue
                entries.append(
                    SongGenreFixes(
                        file_id=token(entry.song),
                        title=entry.labels.title,
                        artist=entry.labels.artist,
                        genres=[g for g in entry.labels.genres if g in genres]
                        + sorted(genres.difference(entry.labels.genres)),
                        voters=entry.voters,
                        telling=_telling(entry.telling),
                        fixes=[song_view(entry.song, fix) for fix in fixes],
                    )
                )
            if not (shared or entries):
                return None
            return AlbumGenreFixes(
                album=album.album,
                album_artist=album.album_artist,
                songs_on_album=album.songs_on_album,
                strength=round(album.strength, 2),
                shared=shared,
                songs=entries,
            )

        return GenreFixes(
            total_albums=len(albums),
            dismissed=dismissed_count,
            albums=[view for view in map(album_view, page) if view is not None],
        )

    def _live_genres(self, songs: list[SongIdentity]) -> dict[SongIdentity, set[str]]:
        """Each song's genres as tagged now; a song missing from the answer no longer exists under that path."""
        if not songs:
            return {}
        found = self._db.library.list_song_tags_for_songs(songs, name_starts_with="genre")
        return {
            song: {str(tag.value) for tag in tags if tag.name == "genre" and tag.namespace == "default"}
            for song, tags in found.items()
        }

    def about(self, genre: str) -> GenreAbout:
        """What *genre* is: Wikipedia's account (cached), its family, the genres it goes with, typical songs."""
        labels, family_of = self._labels()
        carriers = [lab for lab in labels.values() if genre in lab.genres]
        together: Counter[str] = Counter(g for lab in carriers for g in lab.genres if g != genre)
        often = (
            telling_values([(together, len(carriers))], base_rates(list(labels.values())), limit=_OFTEN_WITH)[0]
            if carriers
            else ()
        )
        examples: list[GenreExample] = []
        index = self._index()
        if index is not None:
            reading, _sizes = self._read(index)
            for song, votes, voters in reading.examples.get(genre, ()):
                lab = labels.get(song)
                if lab is not None:
                    examples.append(
                        GenreExample(
                            file_id=encode_song_locator(song),
                            title=lab.title,
                            artist=lab.artist,
                            album=lab.album,
                            votes=votes,
                            voters=voters,
                        )
                    )
        state, wiki = self._wiki(genre)
        return GenreAbout(
            genre=genre,
            family=family_of.get(genre, genre),
            songs=len(carriers),
            wiki=wiki,
            wiki_state=state,
            often_with=_telling(often),
            examples=examples,
        )

    def _wiki(self, genre: str) -> tuple[WikiState, GenreWikiView | None]:
        """The cached Wikipedia answer for *genre*, looked up again once it is no longer fresh."""
        now = now_ms().value
        cached = self._db.app.get_genre_wiki(genre)
        state = cached.get("state") if cached is not None else None
        if (
            cached is not None
            and state in _WIKI_FRESH_MS
            and now - int(cached.get("fetched_ms", 0)) < _WIKI_FRESH_MS[state]
        ):
            return state, _wiki_view(cached)
        try:
            found = fetch_genre_wiki(genre)
        except GenreWikiUnavailableError:
            if cached is not None and cached.get("state") == "found":
                return "found", _wiki_view(cached)  # an old article beats none while Wikipedia is unreachable
            self._db.app.set_genre_wiki(genre, {"state": "unavailable", "fetched_ms": now})
            return "unavailable", None
        if found is None:
            self._db.app.set_genre_wiki(genre, {"state": "none", "fetched_ms": now})
            return "none", None
        answer = {
            "state": "found",
            "fetched_ms": now,
            "title": found.title,
            "description": found.description,
            "extract": found.extract,
            "url": found.url,
        }
        self._db.app.set_genre_wiki(genre, answer)
        return "found", _wiki_view(answer)

    def small_values(self, *, limit: int, offset: int = 0, kept: bool = False) -> SmallGenreValues | None:
        """Genre values with the fewest songs first, with what their sound-alikes tell; ``None`` while no index exists.

        Each value lists its songs with what each song's sound-alikes tell.
        ``kept=True`` lists only the values someone chose to keep.
        """
        index = self._index()
        if index is None:
            return None
        prefix = f"value{_SEP}"
        kept_values = {key[len(prefix) :].split(_SEP, 1)[0] for key in self._kept() if key.startswith(prefix)}

        def include(value: str) -> bool:
            return (value in kept_values) == kept

        with self._lock:
            labels, family_of = self._derive_locked(index)
            derived_index = self._derived_index
            assert derived_index is not None  # set by _derive_locked
            total, page = small_values(
                derived_index,
                self._positions,
                labels,
                family_of,
                base=self._base,
                limit=limit,
                offset=offset,
                include=include if (kept or kept_values) else None,
            )
        return SmallGenreValues(
            total=total,
            kept=len(kept_values),
            values=[
                SmallGenreValue(
                    value=v.value,
                    family=v.family,
                    songs=v.songs,
                    voters=v.voters,
                    values=_telling(v.values),
                    families=_votes(v.families),
                    members=[
                        SmallGenreSong(
                            file_id=encode_song_locator(m.song),
                            title=m.labels.title,
                            artist=m.labels.artist,
                            album=m.labels.album,
                            genres=list(m.labels.genres),
                            voters=m.voters,
                            telling=_telling(m.telling),
                        )
                        for m in v.members
                    ],
                )
                for v in page
            ],
        )


def _wiki_view(answer: dict) -> GenreWikiView | None:
    if answer.get("state") != "found":
        return None
    return GenreWikiView(
        title=str(answer.get("title", "")),
        description=str(answer.get("description", "")),
        extract=str(answer.get("extract", "")),
        url=str(answer.get("url", "")),
    )
