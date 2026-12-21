"""Every test evidences a Large Luigi record, or the run fails.

A test names the record it proves with a ``spec`` marker (its argument is the stable id) on the
test, its class, or its module (``pytestmark``). The check runs at collection, so it
works the same in a checkout and in the image's test stage, offline:

- the id must be in ``tests/specs.json``, the snapshot of approved records the tests
  name (refresh it with ``scripts/tools/export_specs.py``);
- a test without a spec fails unless it is in ``tests/spec_baseline.txt``, the tests
  that were untagged when the check arrived. The baseline only shrinks: a baselined
  test that now names a spec fails until its line is removed, and
  ``--spec-baseline=prune`` removes those lines and the lines of tests that no longer
  exist. Nothing ever adds to it.

Rules for the tests themselves are in Large Luigi, record
20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterable

HERE = Path(__file__).resolve().parent
SPECS = HERE / "specs.json"
BASELINE = HERE / "spec_baseline.txt"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--spec-baseline",
        choices=["check", "prune", "init"],
        default="check",
        help="check (default): enforce spec tags; prune: drop baseline lines that are tagged or gone; "
        "init: write the baseline from every untagged test (only when none exists)",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "spec(stable_id): the Large Luigi record this test evidences")


def _test_id(item: pytest.Item) -> str:
    """The node id without parameters: one baseline line per test function."""
    return item.nodeid.split("[", 1)[0]


def _spec_ids(item: pytest.Item) -> list[str]:
    return [str(arg) for marker in item.iter_markers("spec") for arg in marker.args]


def _read_baseline() -> set[str]:
    if not BASELINE.exists():
        return set()
    return {line.strip() for line in BASELINE.read_text().splitlines() if line.strip() and not line.startswith("#")}


def _write_baseline(lines: Iterable[str]) -> None:
    header = "# Tests untagged when the spec check arrived (tests/spec_check.py). Only ever shrinks.\n"
    BASELINE.write_text(header + "".join(f"{line}\n" for line in sorted(set(lines))))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    mode = config.getoption("--spec-baseline")
    known: dict[str, object] = json.loads(SPECS.read_text()) if SPECS.exists() else {}
    baseline = _read_baseline()
    untagged = {_test_id(item) for item in items if not _spec_ids(item)}

    if mode == "init":
        if BASELINE.exists():
            raise pytest.UsageError(f"{BASELINE.name} exists; it only shrinks (use --spec-baseline=prune)")
        _write_baseline(untagged)
        return
    if mode == "prune":
        collected = {_test_id(item) for item in items}
        # Only lines of collected files can be judged; others stay.
        files = {test_id.split("::", 1)[0] for test_id in collected}
        kept = {line for line in baseline if line.split("::", 1)[0] not in files or line in untagged}
        _write_baseline(kept)
        return

    problems: list[str] = []
    for item in items:
        ids = _spec_ids(item)
        test_id = _test_id(item)
        if not ids and test_id not in baseline:
            problems.append(f"{test_id}: names no spec (@pytest.mark.spec)")
        if ids and test_id in baseline:
            problems.append(f"{test_id}: names a spec but is still in {BASELINE.name} (run --spec-baseline=prune)")
        problems.extend(f"{test_id}: {spec} is not in {SPECS.name}" for spec in ids if spec not in known)
    if problems:
        unique = sorted(set(problems))
        shown = "\n  ".join(unique[:50])
        more = f"\n  ... and {len(unique) - 50} more" if len(unique) > 50 else ""
        raise pytest.UsageError(f"Spec check failed ({len(unique)}):\n  {shown}{more}")
