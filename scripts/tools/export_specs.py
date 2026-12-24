"""Snapshot the Large Luigi records the tests name into tests/specs.json.

The spec check (tests/spec_check.py) runs offline, in a checkout and in the image's
test stage, so it reads this snapshot instead of asking Large Luigi. Run this after
tagging a test with a new record, or when a record changes:

    LUIGI_SERVICE_URL=http://luigi:3000 LUIGI_AGENT_ACCESS_TOKEN_FILE=/path/to/key \\
        python3 scripts/tools/export_specs.py

The variables are the ones the Large Luigi agent plugins use; LUIGI_AGENT_ACCESS_TOKEN
works too. A named record that Large Luigi does not have, or that is no longer
active, fails the export and is listed.

``--markdown PATH`` also writes the records in full, for people: each record's
title, kind, id, text, and the test files that evidence it. A release attaches it
so anyone can read what the release is tested against without Large Luigi.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "tests" / "specs.json"
# Any quoted record id, so an id kept in a constant and passed to mark.spec is found too.
PY_TAG = re.compile(r"""["'](\d{8}-\d{6}-[a-z0-9-]+)["']""")
TS_TAG = re.compile(r"//\s*Spec:\s*(\S+)")


def named_ids() -> dict[str, list[str]]:
    """Each named record id with the test files (repo-relative) that name it."""
    found: dict[str, set[str]] = {}
    sources = [(path, PY_TAG) for path in (ROOT / "tests").rglob("*.py")]
    sources += [(path, TS_TAG) for path in (ROOT / "ui" / "src").rglob("*.test.ts*")]
    for path, tag in sources:
        for stable_id in tag.findall(path.read_text(encoding="utf-8")):
            found.setdefault(stable_id, set()).add(str(path.relative_to(ROOT)))
    return {stable_id: sorted(files) for stable_id, files in found.items()}


def write_markdown(path: Path, records: dict[str, dict], evidence: dict[str, list[str]]) -> None:
    head = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--short=8", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    lines = [
        "# Nomarr specifications",
        "",
        f"The {len(records)} recorded specifications and requirements Nomarr's tests evidence, "
        f"as of commit {head}. Every test names one of these; a test that names none fails the run.",
        "",
    ]
    for stable_id, record in sorted(records.items(), key=lambda item: (str(item[1].get("kind")), item[0])):
        lines += [
            f"## {record.get('title')}",
            "",
            f"{record.get('kind')} `{stable_id}`, version {record.get('version')}",
            "",
            str(record.get("content") or "").strip(),
            "",
            "Evidenced by: " + ", ".join(f"`{file}`" for file in evidence.get(stable_id, [])),
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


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


def get_record(service: str, token: str, stable_id: str) -> dict | None:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "get_governance_record", "arguments": {"stableId": stable_id}},
    }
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
    text = "".join(part.get("text", "") for part in result.get("content", []))
    try:
        record = json.loads(text)
    except json.JSONDecodeError:
        return None
    return record if isinstance(record, dict) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--markdown", type=Path, help="also write the records in full to this Markdown file")
    args = parser.parse_args()
    service = os.environ.get("LUIGI_SERVICE_URL") or sys.exit("set LUIGI_SERVICE_URL")
    token = _token()
    snapshot: dict[str, dict[str, object]] = {}
    records: dict[str, dict] = {}
    missing: list[str] = []
    evidence = named_ids()
    for stable_id in sorted(evidence):
        record = get_record(service, token, stable_id)
        if not record or record.get("lifecycle") != "ACTIVE":
            missing.append(stable_id)
            continue
        records[stable_id] = record
        snapshot[stable_id] = {
            "kind": record.get("kind"),
            "title": record.get("title"),
            "content": record.get("content"),
            "version": record.get("version"),
        }
    SNAPSHOT.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(snapshot)} records -> {SNAPSHOT.relative_to(ROOT)}")
    if args.markdown:
        write_markdown(args.markdown, records, evidence)
        print(f"{len(records)} records in full -> {args.markdown}")
    if missing:
        print("not found or not active:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
