"""Build nomarr/components/seasonal/holiday_songs.json: well-known songs of each season Nomarr knows.

Sources: Wikipedia's categories of holiday songs and Christmas albums, and ``holiday_staples.txt`` beside
this script (radio staples the categories leave out, and category pages that are not songs for the holiday). Titles and artists
come from page titles and short descriptions ("1984 song by Wham!").

    python3 scripts/tools/build_holiday_songs.py --cache /path/to/holiday-cache.json

Slow on purpose: Wikipedia limits anonymous readers, so a full build takes about half an hour. Everything
read is kept in the cache file, so a stopped run goes on where it was; delete the file to read afresh.
Run it when a category has grown or the staples changed, look over the diff, and commit the result.

A song has an ``artist`` when its title alone does not name it: Wikipedia tells the page apart from others
("River (Joni Mitchell song)"), or the staple has no ``*``. Any recording of the other titles counts.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "nomarr" / "components" / "seasonal" / "holiday_songs.json"
STAPLES = Path(__file__).with_name("holiday_staples.txt")
API = "https://en.wikipedia.org/w/api.php"
AGENT = "holiday-song-list-builder/1.0 (script)"
PAUSE_S = 1.5

#: Song categories per season: (category, levels of subcategories to follow). A song two seasons name goes to
#: the first season here (Deck the Halls is a Christmas song that is also in the New Year category).
SONGS: dict[str, tuple[tuple[str, int], ...]] = {
    "christmas": (("Christmas songs", 3),),
    "halloween": (("Halloween songs", 0),),
    "new_year": (("New Year songs", 0),),
    "mardi_gras": (("Mardi Gras songs", 0),),
    "st_patricks": (("Irish folk songs", 0), ("Irish ballads", 0)),
    "fourth_of_july": (("American patriotic songs", 0),),
    "valentines": (),
    "oktoberfest": (),
}
#: Album categories per season: every song of such an album belongs to the season.
ALBUMS: dict[str, tuple[tuple[str, int], ...]] = {"christmas": (("Christmas albums", 3),)}

#: "Title (Artist song)", "Title (song)", "Title (1984 song)", "Title (Schubert)".
LABEL = re.compile(r"^(?P<title>.+?)\s*\((?P<label>[^()]*)\)$")
KIND = re.compile(r"\b(?:song|single|carol|hymn|instrumental|composition|album|EP|soundtrack|mixtape)\b", re.IGNORECASE)
#: "1984 single by Wham!", "2020 studio album by Carrie Underwood".
BY = re.compile(r"\b(?:by|from)\s+(?P<artist>.+)$")
SONG_WORDS = re.compile(
    r"\b(?:song|single|carol|hymn|ballad|composition|instrumental|tune|aria|recorded|anthem|march|theme)\b",
    re.IGNORECASE,
)
ALBUM_WORDS = re.compile(r"\b(?:album|EP|extended play|mixtape)\b", re.IGNORECASE)


class Wikipedia:
    """Reads categories and short descriptions, keeping every answer in the cache file."""

    def __init__(self, cache: Path) -> None:
        self._path = cache
        self._data = json.loads(cache.read_text()) if cache.exists() else {"categories": {}, "pages": {}}

    def _save(self) -> None:
        self._path.write_text(json.dumps(self._data, ensure_ascii=False))

    def _get(self, **params: str | int) -> dict:
        query = urllib.parse.urlencode({**params, "action": "query", "format": "json", "formatversion": 2})
        request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": AGENT})
        for _ in range(8):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    answer = json.load(response)
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 503):
                    raise
                time.sleep(int(exc.headers.get("Retry-After") or 15) + 5)
                continue
            time.sleep(PAUSE_S)
            return answer
        msg = "Wikipedia keeps refusing; run again later, the cache is kept."
        raise SystemExit(msg)

    def category(self, name: str) -> dict[str, list[str]]:
        """``{"pages": [...], "subs": [...]}`` of one category."""
        known = self._data["categories"]
        if name not in known:
            pages: list[str] = []
            subs: list[str] = []
            more: dict = {}
            while True:
                answer = self._get(
                    list="categorymembers",
                    cmtitle=f"Category:{name}",
                    cmlimit=500,
                    cmtype="page|subcat",
                    cmnamespace="0|14",
                    **more,
                )
                for member in answer["query"]["categorymembers"]:
                    if member["ns"] == 14:
                        subs.append(member["title"].partition(":")[2])
                    else:
                        pages.append(member["title"])
                more = answer.get("continue") or {}
                if not more:
                    break
            known[name] = {"pages": pages, "subs": subs}
            self._save()
        return known[name]

    def tree(self, root: str, depth: int) -> list[str]:
        """Page titles of a category and its subcategories down to *depth*."""
        seen: set[str] = set()
        todo = [(root, 0)]
        pages: dict[str, None] = {}
        while todo:
            name, level = todo.pop(0)
            if name in seen:
                continue
            seen.add(name)
            found = self.category(name)
            pages.update(dict.fromkeys(found["pages"]))
            if level < depth:
                todo += [(sub, level + 1) for sub in found["subs"]]
        return list(pages)

    def describe(self, titles: list[str]) -> dict[str, str]:
        """Each page's short description; "" for a page without one, no entry for a page that does not exist."""
        known = self._data["pages"]
        wanted = [t for t in dict.fromkeys(titles) if t not in known]
        for i in range(0, len(wanted), 50):
            batch = wanted[i : i + 50]
            answer = self._get(prop="description", titles="|".join(batch), redirects=1)["query"]
            moved = {r["from"]: r["to"] for r in [*answer.get("normalized", []), *answer.get("redirects", [])]}
            found = {p["title"]: p.get("description", "") for p in answer["pages"] if not p.get("missing")}
            for title in batch:
                target = title
                for _ in range(3):
                    target = moved.get(target, target)
                known[title] = found.get(target)
            self._save()
            print(f"  read {min(i + 50, len(wanted))} of {len(wanted)} descriptions", flush=True)
        return {t: known[t] for t in titles if known[t] is not None}


def _artist(description: str) -> str:
    match = BY.search(description)
    return match["artist"].strip() if match else ""


def _page_entry(page: str, description: str) -> dict[str, str]:
    """``{"title", "artist"?}`` of a song page; the artist only when Wikipedia needs one to tell the page apart."""
    match = LABEL.match(page)
    label = match["label"] if match else ""
    described = _artist(description)
    if not match or not (KIND.search(label) or described):
        return {"title": page}
    named = re.sub(r"\b\d{4}\b", "", KIND.sub("", label)).strip()
    return {"title": match["title"], "artist": named or described}


def songs_from_categories(wiki: Wikipedia, season: str, left_out: set[str]) -> list[dict[str, str]]:
    pages = [p for root, depth in SONGS[season] for p in wiki.tree(root, depth)]
    described = wiki.describe(pages)
    out = []
    for page in dict.fromkeys(pages):
        if page in left_out:
            continue
        description = described.get(page, "")
        match = LABEL.match(page)
        named_song = bool(match and KIND.search(match["label"]) and not ALBUM_WORDS.search(match["label"]))
        if page.startswith("List of ") or not (named_song or SONG_WORDS.search(description)):
            continue
        entry = _page_entry(page, description)
        if "artist" in entry and not entry["artist"]:
            continue  # "Holiday (song)" with no artist known: the title alone says nothing
        out.append(entry)
    return out


def albums_from_categories(wiki: Wikipedia, season: str) -> list[dict[str, str]]:
    pages = [p for root, depth in ALBUMS.get(season, ()) for p in wiki.tree(root, depth)]
    described = wiki.describe(pages)
    out = []
    for page in dict.fromkeys(pages):
        description = described.get(page, "")
        artist = _artist(description)
        if ALBUM_WORDS.search(description) and artist:
            match = LABEL.match(page)
            title = match["title"] if match and ALBUM_WORDS.search(match["label"]) else page
            out.append({"title": title, "artist": artist})
    return out


class Staple(NamedTuple):
    title: str
    artist: str
    #: Any recording counts, not only the artist's.
    any_recording: bool
    #: Kept although Wikipedia has no page for it.
    unlisted: bool


def read_staples() -> tuple[dict[str, list[Staple]], dict[str, set[str]]]:
    """Each season's staples, and the pages of its categories to leave out."""
    out: dict[str, list[Staple]] = {}
    left_out: dict[str, set[str]] = {}
    season = ""
    for raw in STAPLES.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            season = line.strip("[]")
            out[season], left_out[season] = [], set()
            continue
        title, _, artist = (part.strip() for part in line.partition(" | "))
        if title.startswith("- "):
            left_out[season].add(title.removeprefix("- "))
            continue
        name = title.removeprefix("+")
        out[season].append(Staple(name.removeprefix("*"), artist, name.startswith("*"), title.startswith("+")))
    return out, left_out


def songs_from_staples(wiki: Wikipedia, staples: list[Staple]) -> tuple[list[dict[str, str]], list[str]]:
    """The staples to list, and the ones without a song page on Wikipedia that are not marked as such."""

    def names(title: str, artist: str) -> list[str]:
        return [f"{title} ({artist} song)", f"{title} (song)", title]

    described = wiki.describe([name for title, artist, *_ in staples for name in names(title, artist)])
    out, missing = [], []
    for title, artist, any_recording, unlisted in staples:
        if unlisted or any(
            SONG_WORDS.search(described.get(n, "")) or (n in described and n != title) for n in names(title, artist)
        ):
            out.append({"title": title} if any_recording else {"title": title, "artist": artist})
        else:
            missing.append(f"{title} | {artist}")
    return out, missing


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", type=Path, required=True, help="File that keeps what was read from Wikipedia.")
    wiki = Wikipedia(parser.parse_args().cache)
    staples, left_out = read_staples()
    if unknown := staples.keys() - SONGS.keys():
        msg = f"Unknown seasons in {STAPLES.name}: {', '.join(sorted(unknown))}"
        raise SystemExit(msg)
    staple_season = {s.title.casefold(): season for season, songs in staples.items() for s in songs}
    taken: set[tuple[str, str]] = set()
    result: dict[str, dict[str, list[dict[str, str]]]] = {}
    for season in SONGS:
        found, missing = songs_from_staples(wiki, staples.get(season, []))
        if missing:
            print(f"{season}: not found on Wikipedia, left out: {missing}")
        songs = []
        for entry in [*songs_from_categories(wiki, season, left_out.get(season, set())), *found]:
            key = (entry["title"].casefold(), entry.get("artist", "").casefold())
            if staple_season.get(key[0], season) != season:
                continue
            if key not in taken and (key[0], "") not in taken:
                taken.add(key)
                songs.append(entry)
        albums = albums_from_categories(wiki, season)
        by_title = lambda e: (e["title"].casefold(), e.get("artist", "").casefold())  # noqa: E731
        result[season] = {"songs": sorted(songs, key=by_title), "albums": sorted(albums, key=by_title)}
        print(f"{season}: {len(songs)} songs, {len(albums)} albums", flush=True)
    lines = [
        json.dumps(season)
        + ": {\n"
        + ",\n".join(
            f'  "{kind}": [\n' + ",\n".join("   " + json.dumps(e, ensure_ascii=False) for e in entries) + "\n  ]"
            for kind, entries in parts.items()
        )
        + "\n }"
        for season, parts in result.items()
    ]
    OUT.write_text("{\n " + ",\n ".join(lines) + "\n}\n")


if __name__ == "__main__":
    main()
