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
  exist. Nothing ever adds to it;
- a test also quotes the sentence of that record it proves, with a ``proves`` marker. The
  quote must be in the record's text (case, spacing and punctuation do not count), so a
  record that changes stops the tests that quoted the old text. Tests from before this
  rule are in ``tests/proves_baseline.txt``, which only shrinks in the same way.

The UI tests follow the same rule with two comment lines above each test, ``// Spec: <id>``
and ``// Proves: <sentence>``; they are read here whenever the checkout has the UI.

A quote shows what a test claims, not that the claim is true: that is judged in review,
where the test is marked as evidence of its record in Large Luigi.

Rules for the tests themselves are in Large Luigi, record
20261221-011205-every-nomarr-test-proves-a-recorded-spec-or-requirement.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterable

HERE = Path(__file__).resolve().parent
SPECS = HERE / "specs.json"
UI_SOURCE = HERE.parent / "ui" / "src"
BASELINE = HERE / "spec_baseline.txt"
PROVES_BASELINE = HERE / "proves_baseline.txt"
# A quote shorter than this could be found in almost any record.
MIN_QUOTE_WORDS = 4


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
    config.addinivalue_line("markers", "proves(sentence): the sentence of that record this test proves, quoted")


def _test_id(item: pytest.Item) -> str:
    """The node id without parameters: one baseline line per test function."""
    return item.nodeid.split("[", 1)[0]


def _spec_ids(item: pytest.Item) -> list[str]:
    return [str(arg) for marker in item.iter_markers("spec") for arg in marker.args]


def _quotes(item: pytest.Item) -> list[str]:
    return [str(arg) for marker in item.iter_markers("proves") for arg in marker.args]


def _words(text: str) -> str:
    """The text as bare words, so a quote matches whatever the case, spacing or punctuation."""
    return " " + " ".join(re.findall(r"\w+", text.lower())) + " "


def _quote_problem(quote: str, specs: list[str], known: dict[str, dict[str, object]]) -> str | None:
    if len(_words(quote).split()) < MIN_QUOTE_WORDS:
        return f"quotes fewer than {MIN_QUOTE_WORDS} words: {quote!r}"
    if any(
        _words(quote) in _words(str(known[spec].get(field) or ""))
        for spec in specs
        if spec in known
        for field in ("title", "content")
    ):
        return None
    return f"quotes a sentence its record does not say: {quote!r}"


@dataclass(frozen=True, slots=True)
class NamedTest:
    """A test, the records it names and the sentences it quotes."""

    test_id: str
    specs: list[str]
    quotes: list[str]


def ui_tests(source: Path) -> list[NamedTest]:
    """Every ``it(...)`` or ``test(...)`` of the UI test files under *source*."""
    found: list[NamedTest] = []
    for path in sorted(source.rglob("*.test.ts*")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines):
            if not re.match(r"\s*(?:it|test)(?:\.\w+)*\(", line):
                continue
            above: list[str] = []
            for comment in reversed(lines[:number]):
                if not comment.strip().startswith("//"):
                    break
                above.append(comment.strip().removeprefix("//").strip())
            title = re.search(r"""(?<=[(\s])(["'`])(.+?)\1,\s""", "\n".join(lines[number : number + 12]) + "\n")
            found.append(
                NamedTest(
                    f"ui/src/{path.relative_to(source).as_posix()}::{title[2] if title else number + 1}",
                    [text.removeprefix("Spec:").strip() for text in above if text.startswith("Spec:")],
                    [text.removeprefix("Proves:").strip() for text in above if text.startswith("Proves:")],
                )
            )
    return found


def _read_baseline(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {line.strip() for line in path.read_text().splitlines() if line.strip() and not line.startswith("#")}


def _write_baseline(path: Path, lines: Iterable[str]) -> None:
    what = "untagged when the spec check arrived" if path == BASELINE else "without a quote when quotes became required"
    header = f"# Tests {what} (tests/spec_check.py). Only ever shrinks.\n"
    path.write_text(header + "".join(f"{line}\n" for line in sorted(set(lines))))


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    mode = config.getoption("--spec-baseline")
    tests = [NamedTest(_test_id(item), _spec_ids(item), _quotes(item)) for item in items] + ui_tests(UI_SOURCE)
    # What each baseline still excuses: tests that name no record, and tests that quote no sentence.
    excused = {
        BASELINE: {test.test_id for test in tests if not test.specs},
        PROVES_BASELINE: {test.test_id for test in tests if not test.quotes},
    }
    if mode == "init":
        absent = [path for path in excused if not path.exists()]
        if not absent:
            raise pytest.UsageError("the baselines exist; they only shrink (use --spec-baseline=prune)")
        for path in absent:
            _write_baseline(path, excused[path])
        return
    if mode == "prune":
        # Only lines of collected files can be judged; others stay.
        files = {test.test_id.split("::", 1)[0] for test in tests}
        for path, still in excused.items():
            kept = {line for line in _read_baseline(path) if line.split("::", 1)[0] not in files or line in still}
            _write_baseline(path, kept)
        return
    if problems := _problems(tests):
        shown = "\n  ".join(problems[:50])
        more = f"\n  ... and {len(problems) - 50} more" if len(problems) > 50 else ""
        raise pytest.UsageError(f"Spec check failed ({len(problems)}):\n  {shown}{more}")


def _problems(tests: list[NamedTest]) -> list[str]:
    known: dict[str, dict[str, object]] = json.loads(SPECS.read_text()) if SPECS.exists() else {}
    baseline, unquoted = _read_baseline(BASELINE), _read_baseline(PROVES_BASELINE)
    problems: set[str] = set()
    for test in tests:
        name = test.test_id
        if not test.specs and name not in baseline:
            problems.add(f"{name}: names no spec (@pytest.mark.spec, or // Spec: in the UI)")
        if test.specs and name in baseline:
            problems.add(f"{name}: names a spec but is still in {BASELINE.name} (run --spec-baseline=prune)")
        problems.update(f"{name}: {spec} is not in {SPECS.name}" for spec in test.specs if spec not in known)
        if not test.quotes and name not in unquoted:
            problems.add(f"{name}: quotes no sentence of its record (@pytest.mark.proves, or // Proves: in the UI)")
        if test.quotes and name in unquoted:
            problems.add(f"{name}: has a quote but is still in {PROVES_BASELINE.name} (run --spec-baseline=prune)")
        problems.update(
            f"{name}: {problem}" for quote in test.quotes if (problem := _quote_problem(quote, test.specs, known))
        )
    return sorted(problems)
