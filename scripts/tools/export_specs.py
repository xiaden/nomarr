"""Copy Nomarr's records out of Large Luigi into the repository.

Two copies are written:

- ``tests/specs.json``: the records the tests name. The spec check (tests/spec_check.py)
  runs offline, in a checkout and in the image's test stage, so it reads this snapshot.
- ``docs/specifications/``: every record of Nomarr as Markdown, for people without
  Large Luigi: the requirements in one file, and the intents and specifications by area,
  each with the requirements it serves and the test files that prove it.

Run this after tagging a test with a new record, or when a record changes:

    LUIGI_SERVICE_URL=http://luigi:3000 LUIGI_AGENT_ACCESS_TOKEN_FILE=/path/to/key \\
        python3 scripts/tools/export_specs.py

The variables are the ones the Large Luigi agent plugins use; LUIGI_AGENT_ACCESS_TOKEN
works too. A named record that Large Luigi does not have, or that is no longer
active, fails the export and is listed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "tests" / "specs.json"
# Any quoted record id, so an id kept in a constant and passed to mark.spec is found too.
PY_TAG = re.compile(r"""["'](\d{8}-\d{6}-[a-z0-9-]+)["']""")
TS_TAG = re.compile(r"//\s*Spec:\s*(\S+)")
SPECIFICATIONS = ROOT / "docs" / "specifications"
# Area file, its title, and the words of a path that put a record there. A record's paths are its scopes,
# or else the tests that prove it; the area most of them match gets the record, the earlier one on a tie.
# A record whose paths match none goes by its own name, then by the records it is linked to.
AREAS = (
    ("playlists", "Playlists and Navidrome", r"navidrome|playlist|mood_mix|song_mix|season"),
    ("research", "Research", r"research|segmentation|section_|head_share"),
    ("curate", "Curate: tags, formats, duplicates, Lidarr", r"tagging|curat|genre|duplicate|conver|lidarr|tag_"),
    ("explore", "Search, similarity and the library map", r"vector|vibe|text_search|library_map|neighbour|analytics"),
    ("analysis", "Analysis and calibration", r"/ml/|ml_|calibration|processing|vram|gpu"),
    ("library", "Library, scans and files", r"library|scan|metadata|watcher|files_helper|fs_"),
    ("workers", "Workers and background jobs", r"worker|health|background|pipeline|restart|memory"),
    ("interface", "The web pages", r"^ui/"),
    (
        "api",
        "API, sign-in and settings",
        r"interfaces|auth|config|secret|throttle|preferences|password|sign-in|openapi",
    ),
    ("storage", "Storage", r"persistence|alembic|database|pg_"),
    ("build", "Build, release and tests", r"^docker|^tests|^scripts|^ui-code|^the-test-run|^every-nomarr-test"),
)
KINDS = {"ASR": "Requirement", "CSR": "Intent", "SPEC": "Specification"}


def named_ids() -> dict[str, list[str]]:
    """Each named record id with the test files (repo-relative) that name it."""
    found: dict[str, set[str]] = {}
    sources = [(path, PY_TAG) for path in (ROOT / "tests").rglob("*.py")]
    sources += [(path, TS_TAG) for path in (ROOT / "ui" / "src").rglob("*.test.ts*")]
    for path, tag in sources:
        for stable_id in tag.findall(path.read_text(encoding="utf-8")):
            found.setdefault(stable_id, set()).add(str(path.relative_to(ROOT)))
    return {stable_id: sorted(files) for stable_id, files in found.items()}


def _area(paths: list[str]) -> str | None:
    """The area most of the *paths* belong to, or None when none of them says."""
    votes = Counter(key for path in paths for key in [_first_area(path)] if key)
    order = [key for key, _, _ in AREAS]
    return min(votes, key=lambda key: (-votes[key], order.index(key))) if votes else None


def _first_area(path: str) -> str | None:
    return next((key for key, _, words in AREAS if re.search(words, path)), None)


def write_markdown(folder: Path, records: dict[str, dict], serves: dict[str, list[str]]) -> None:
    """Write the requirements, one file per area, and an index into *folder*."""
    evidence = named_ids()
    home: dict[str, str | None] = {}
    for key, record in records.items():
        paths = [str(scope["target"]) for scope in record.get("scopes") or []] or evidence.get(key, [])
        name = key.split("-", 2)[2]
        home[key] = "requirements" if record["kind"] == "ASR" else _area(paths) or _area([name])
    for key in records:
        near = [home[other] for other in records if other in serves[key] or key in serves[other]]
        home[key] = home[key] or next((area for area in near if area and area != "requirements"), "build")

    def link(key: str) -> str:
        return f"[{records[key]['title']}]({home[key]}.md#{key})"

    def entry(key: str) -> list[str]:
        record = records[key]
        lines = [f'<a id="{key}"></a>', "", f"## {record['title']}", ""]
        lines += [f"{KINDS[record['kind']]} `{key}`, version {record['version']}", "", record["content"].strip(), ""]
        served = [other for other in records if key in serves[other]]
        if serves[key]:
            lines += ["Serves:", "", *(f"- {link(other)}" for other in sorted(serves[key])), ""]
        if served:
            lines += ["Served by:", "", *(f"- {link(other)}" for other in served), ""]
        if key in evidence:
            lines += ["Proven by:", "", *(f"- `{file}`" for file in evidence[key]), ""]
        return lines

    files = [("requirements", "Requirements", ""), *AREAS]
    index = [
        "# Specifications",
        "",
        "What Nomarr promises and the choices behind it. A requirement holds for the whole application. An",
        "intent is a requirement on code that exists only because this is Nomarr. A specification is a way of",
        "meeting one of these that is not obvious or is easily undone by mistake. Every automated test names one",
        "and quotes the sentence it proves; a test that does not fails the run (see `tests/TEST_STRUCTURE.md`).",
        "",
        "These files are written by `scripts/tools/export_specs.py` from Large Luigi, where the records are kept.",
        "Change a record there, not here. Older design decisions are in `artifacts/decisions/`; the ASR numbers",
        "they mention belong to requirements that these replaced.",
        "",
        "| File | Records |",
        "|---|---|",
    ]
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.md"):
        old.unlink()
    for name, title, _ in files:
        keys = sorted((key for key in records if home[key] == name), key=lambda key: str(records[key]["title"]).lower())
        if not keys:
            continue
        index.append(f"| [{title}]({name}.md) | {len(keys)} |")
        lines = [f"# {title}", "", "[All specifications](README.md)", ""]
        lines += [line for key in keys for line in entry(key)]
        (folder / f"{name}.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    (folder / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8")


def _token() -> str:
    if token := os.environ.get("LUIGI_AGENT_ACCESS_TOKEN"):
        return token.strip()
    if path := os.environ.get("LUIGI_AGENT_ACCESS_TOKEN_FILE"):
        return Path(path).read_text(encoding="utf-8").strip()
    sys.exit("set LUIGI_AGENT_ACCESS_TOKEN or LUIGI_AGENT_ACCESS_TOKEN_FILE")


def _remote() -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), "remote", "get-url", "origin"], check=True, capture_output=True, text=True
    ).stdout.strip()


def ask(service: str, token: str, tool: str, arguments: dict[str, object]) -> object:
    """The answer of one Large Luigi tool, or None when it refuses or knows no such record."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}
    request = urllib.request.Request(
        f"{service.rstrip('/')}/mcp",
        data=json.dumps(body).encode(),
        headers={
            "authorization": f"Bearer {token}",
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
            "mcp-protocol-version": "2025-06-18",
            "x-luigi-agent-context": json.dumps({"sessionId": "nomarr-export-specs", "remote": _remote()}),
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        raw = response.read().decode()
    line = next((entry for entry in raw.splitlines() if entry.startswith("data:")), None)
    message = json.loads(line[5:] if line else raw)
    result = message.get("result") or {}
    if message.get("error") or result.get("isError"):
        return None
    try:
        return json.loads("".join(part.get("text", "") for part in result.get("content", [])))
    except json.JSONDecodeError:
        return None


def main() -> int:
    service = os.environ.get("LUIGI_SERVICE_URL") or sys.exit("set LUIGI_SERVICE_URL")
    token = _token()

    def active(stable_id: str) -> dict | None:
        record = ask(service, token, "get_governance_record", {"stableId": stable_id})
        return record if isinstance(record, dict) and record.get("lifecycle") == "ACTIVE" else None

    evidence = named_ids()
    records = {stable_id: record for stable_id in sorted(evidence) if (record := active(stable_id))}
    missing = sorted(set(evidence) - set(records))
    snapshot = {
        stable_id: {field: record.get(field) for field in ("kind", "title", "content", "version")}
        for stable_id, record in records.items()
    }
    SNAPSHOT.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(snapshot)} records -> {SNAPSHOT.relative_to(ROOT)}")

    # The records no test names. Large Luigi has no list of a repository's records, and a search gives 100 at
    # most, so they come from three places: the last export, searches by area and for the newest, and the links
    # of every record found.
    here = Counter(scope["repository_id"] for record in records.values() for scope in record["scopes"])
    ours = here.most_common(1)[0][0] if here else None

    def add(stable_id: str, *, scoped: bool = False) -> None:
        """Take the record in unless it is another repository's; *scoped*: only when it names a file of ours."""
        record = None if stable_id in records else active(stable_id)
        if not record or (scoped and not record["scopes"]):
            return
        if all(scope["repository_id"] == ours for scope in record["scopes"]):
            records[stable_id] = record

    for file in SPECIFICATIONS.glob("*.md"):
        for stable_id in re.findall(r'<a id="([^"]+)"></a>', file.read_text(encoding="utf-8")):
            add(stable_id)
    for query in ("", *(f"{title} {words.replace('|', ' ')}" for _, title, words in AREAS)):
        found = ask(service, token, "search_governance", {"query": re.sub(r"[^\w ]", " ", query), "limit": 100})
        for hit in found if isinstance(found, list) else []:
            if hit["lifecycle"] == "ACTIVE" and not hit.get("pending"):
                add(hit["stable_id"], scoped=True)
    serves: dict[str, list[str]] = {}
    while todo := [stable_id for stable_id in records if stable_id not in serves]:
        for stable_id in todo:
            answer = ask(service, token, "list_related_governance", {"stableId": stable_id})
            related = answer.get("related", []) if isinstance(answer, dict) else []
            links = [o for o in related if o["relation"] in {"SATISFIES", "REFINES"} and o["lifecycle"] == "ACTIVE"]
            for other in links:
                add(other["stableId"])
            outgoing = [o["stableId"] for o in links if o["direction"] == "OUTGOING" and o["stableId"] in records]
            serves[stable_id] = list(dict.fromkeys(outgoing))
    write_markdown(SPECIFICATIONS, records, serves)
    print(f"{len(records)} records -> {SPECIFICATIONS.relative_to(ROOT)}/")
    if missing:
        print("not found or not active:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
