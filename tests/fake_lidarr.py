"""A fake Lidarr over real HTTP, for tests of the Lidarr connection. Tests never call a real Lidarr.

Answers in the shapes of Lidarr 3.1's v1 API (read from a running instance's read-only GETs and
from the reacquire script): ``/system/status``, ``/rootfolder``, ``/artist``, ``/trackfile``,
``/album/{id}``, ``/queue``, ``/history`` (imports), ``/health``, ``/release`` (interactive search, and the grab), ``/artist/lookup``, adding an
artist, ``/manualimport``, and ``/command``.
It requires the right ``X-Api-Key`` and records every request.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

API_KEY = "fake-lidarr-key-0123456789abcdef"


class FakeLidarr:
    """Holds what the fake serves and what it was asked."""

    def __init__(self) -> None:
        self.root_folders = [
            {
                "id": 1,
                "path": "/data/media/music/Music",
                "accessible": True,
                "defaultQualityProfileId": 3,
                "defaultMetadataProfileId": 1,
                "defaultTags": [],
            }
        ]
        self.known_artists: list[dict[str, Any]] = []  # what the metadata server knows (artist lookup)
        self.lookup_failures = 0  # answer this many lookups with a 503 first
        self.command_queue: list[dict[str, Any]] = []  # what Lidarr is doing or has queued
        self.artists: list[dict[str, Any]] = []
        self.track_files: dict[int, list[dict[str, Any]]] = {}  # artist id -> track files
        self.albums: dict[int, dict[str, Any]] = {}
        self.releases: dict[int, list[dict[str, Any]]] = {}  # album id -> interactive search results
        self.guesses: dict[str, list[dict[str, Any]]] = {}  # folder -> manual-import items
        self.queue: list[dict[str, Any]] = []
        self.imports: list[dict[str, Any]] = []  # the history entries of files put in place
        self.health: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str, Any, str | None]] = []  # method, path, body, api key sent
        self.status_override: int | None = None  # answer every call with this status
        self.redirect_to: str | None = None  # answer every call with a 302 to this URL
        self.fail_commands = False
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def add_artist(self, artist_id: int, name: str, folder: str, files: int = 0) -> None:
        self.artists.append(
            {
                "id": artist_id,
                "artistName": name,
                "path": f"/data/media/music/Music/{folder}",
                "monitored": False,
                "statistics": {"trackFileCount": files},
            }
        )

    def add_track_file(self, artist_id: int, album_id: int, path: str) -> None:
        self.track_files.setdefault(artist_id, []).append(
            {
                "artistId": artist_id,
                "albumId": album_id,
                "path": path,
                "id": len(self.track_files.get(artist_id, [])) + 1,
            }
        )

    def import_file(self, album_id: int, path: str, at_ms: int) -> None:
        """Put a downloaded file in place: the history then holds an entry for it."""
        date = datetime.fromtimestamp(at_ms / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%S.%f0Z")
        data = {"droppedPath": "/downloads/x.flac", "importedPath": f"/data/media/music/Music/{path}"}
        self.imports.append({"albumId": album_id, "eventType": "trackFileImported", "date": date, "data": data})

    def add_album(self, album_id: int, title: str) -> None:
        self.albums[album_id] = {"id": album_id, "title": title, "monitored": False}

    def artists_added(self) -> list[dict[str, Any]]:
        return [c[2] for c in self.calls if c[0] == "POST" and c[1] == "/api/v1/artist"]

    def queue_scan(self, folder: str, status: str = "queued") -> None:
        self.command_queue = [{"name": "RescanFolders", "status": status, "body": {"folders": [folder]}}]

    def guess(self, folder: str, file: str, album_id: int, track: dict[str, Any], **extra: Any) -> None:
        """Lidarr takes *file* (its title and length in *extra*) for *track* of *album_id*."""
        folder = f"/data/media/music/Music/{folder}"
        item = {
            "path": f"{folder}/{file}",
            "artist": {"id": 1},
            "album": self.albums[album_id],
            "albumReleaseId": album_id * 10,
            "tracks": [{"duration": 180_000, "hasFile": False, **track}],
            "quality": {"quality": {"id": 19, "name": "OGG Vorbis Q5"}, "revision": {"version": 1}},
            "audioTags": {"title": track["title"], "duration": "00:03:00.0047500", **extra},
            "rejections": [{"reason": "Album match is not close enough: 66.8% vs 80%", "type": "permanent"}],
        }
        self.guesses.setdefault(folder, []).append(item)

    def take_in(self, artist_id: int = 1) -> None:
        """Finish the queued manual import: its files become track files."""
        for file in self.command_queue[0]["body"]["files"]:
            self.add_track_file(artist_id, file["albumId"], file["path"])
        self.command_queue[0]["status"] = "completed"

    def commands(self) -> list[dict[str, Any]]:
        return [c[2] for c in self.calls if c[0] == "POST" and c[1] == "/api/v1/command"]

    def grabs(self) -> list[dict[str, Any]]:
        return [c[2] for c in self.calls if c[0] == "POST" and c[1] == "/api/v1/release"]

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                return

            def _send(self, status: int, payload: object) -> None:
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _route(self, method: str) -> None:
                parts = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(parts.query).items()}
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length)) if length else None
                key = self.headers.get("X-Api-Key")
                fake.calls.append((method, parts.path, body, key))
                if fake.redirect_to is not None:
                    self.send_response(302)
                    self.send_header("Location", fake.redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if fake.status_override is not None:
                    self._send(fake.status_override, {"message": "forced"})
                    return
                if key != API_KEY:
                    self._send(401, {"error": "Unauthorized"})
                    return
                self._send(*fake._answer(method, parts.path, query, body))

            def do_GET(self) -> None:
                self._route("GET")

            def do_POST(self) -> None:
                self._route("POST")

        return Handler

    def _answer(self, method: str, path: str, query: dict[str, str], body: Any) -> tuple[int, object]:
        prefix = "/api/v1"
        route = path.removeprefix(prefix)
        if method == "GET" and route == "/system/status":
            return 200, {"appName": "Lidarr", "version": "3.1.2.4913"}
        if method == "GET" and route == "/rootfolder":
            return 200, self.root_folders
        if method == "GET" and route == "/artist":
            return 200, self.artists
        if method == "GET" and route == "/artist/lookup":
            if self.lookup_failures:
                self.lookup_failures -= 1
                return 503, {"message": "busy"}
            return 200, self.known_artists
        if method == "POST" and route == "/artist":
            self.artists.append({**body, "id": 100 + len(self.artists)})
            self.queue_scan(body["path"])
            return 201, self.artists[-1]
        if method == "GET" and route == "/command":
            return 200, self.command_queue
        if method == "GET" and route == "/manualimport":
            assert query["replaceExistingFiles"] == "false"  # true would make Lidarr drop the files it has
            return 200, self.guesses.get(query["folder"], [])
        if method == "GET" and route == "/trackfile":
            return 200, self.track_files.get(int(query["artistId"]), [])
        if method == "GET" and route.startswith("/album/"):
            album = self.albums.get(int(route.rsplit("/", 1)[1]))
            return (200, album) if album else (404, {"message": "NotFound"})
        if method == "GET" and route == "/queue":
            return 200, {"page": 1, "pageSize": 1000, "totalRecords": len(self.queue), "records": self.queue}
        if method == "GET" and route == "/history":
            assert query["eventType"] == "3"  # files put in place
            records = [r for r in self.imports if r["albumId"] == int(query["albumId"])]
            return 200, {"page": 1, "pageSize": 1000, "totalRecords": len(records), "records": records}
        if method == "GET" and route == "/health":
            return 200, self.health
        if method == "GET" and route == "/release":
            return 200, self.releases.get(int(query["albumId"]), [])
        if method == "POST" and route == "/release":
            return 200, {"guid": body["guid"]}
        if method == "POST" and route == "/command":
            if self.fail_commands:
                return 500, {"message": "boom"}
            if body["name"] == "ManualImport":
                self.command_queue = [{"name": "ManualImport", "status": "queued", "body": body}]
            return 201, {"id": len(self.commands()), "name": body["name"], "status": "queued"}
        return 404, {"message": "NotFound"}


def release(
    title: str, quality: str, *, size: int = 100, rejections: list[str] | None = None, **extra: Any
) -> dict[str, Any]:
    """An interactive-search result in Lidarr's shape."""
    return {
        "guid": f"guid-{title}",
        "indexerId": 7,
        "title": title,
        "size": size,
        "quality": {"quality": {"id": 6, "name": quality}, "revision": {"version": 1, "real": 0, "isRepack": False}},
        "rejections": rejections or [],
        "downloadAllowed": True,
        "discography": False,
        **extra,
    }


@pytest.fixture
def fake_lidarr() -> Iterator[FakeLidarr]:
    server = FakeLidarr()
    server.start()
    try:
        yield server
    finally:
        server.stop()
