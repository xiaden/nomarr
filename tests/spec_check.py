"""Every test evidences a Large Luigi record, or the run fails.

A test names the record it proves with a ``spec`` marker (its argument is the stable id) on the
test, its class, or its module (``pytestmark``). The check runs at collection, so it
works the same in a checkout and in the image's test stage, offline:

- the id must be in ``tests/specs.json``, the snapshot of approved records the tests
  name (refresh it with ``scripts/tools/export_specs.py``);
- a test without a spec fails;
- a test also quotes the sentence of that record it proves, with a ``proves`` marker. The
  quote must be in the record's text (case, spacing and punctuation do not count), so a
  record that changes stops the tests that quoted the old text.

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

import pytest

HERE = Path(__file__).resolve().parent
SPECS = HERE / "specs.json"
UI_SOURCE = HERE.parent / "ui" / "src"
# A quote shorter than this could be found in almost any record.
MIN_QUOTE_WORDS = 4


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "spec(stable_id): the Large Luigi record this test evidences")
    config.addinivalue_line("markers", "proves(sentence): the sentence of that record this test proves, quoted")


def _test_id(item: pytest.Item) -> str:
    """The node id without parameters."""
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


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    tests = [NamedTest(_test_id(item), _spec_ids(item), _quotes(item)) for item in items] + ui_tests(UI_SOURCE)
    if problems := _problems(tests):
        shown = "\n  ".join(problems[:50])
        more = f"\n  ... and {len(problems) - 50} more" if len(problems) > 50 else ""
        raise pytest.UsageError(f"Spec check failed ({len(problems)}):\n  {shown}{more}")


def _problems(tests: list[NamedTest]) -> list[str]:
    known: dict[str, dict[str, object]] = json.loads(SPECS.read_text()) if SPECS.exists() else {}
    problems: set[str] = set()
    for test in tests:
        name = test.test_id
        if not test.specs:
            problems.add(f"{name}: names no spec (@pytest.mark.spec, or // Spec: in the UI)")
        problems.update(f"{name}: {spec} is not in {SPECS.name}" for spec in test.specs if spec not in known)
        if not test.quotes:
            problems.add(f"{name}: quotes no sentence of its record (@pytest.mark.proves, or // Proves: in the UI)")
        problems.update(
            f"{name}: {problem}" for quote in test.quotes if (problem := _quote_problem(quote, test.specs, known))
        )
    return sorted(problems)
