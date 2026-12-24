"""The spec check stops any test that evidences no approved record or quotes none of its text."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
import spec_check

if TYPE_CHECKING:
    from pathlib import Path

KNOWN = "a-known-record"
SAID = "A stopped task stays stopped"


class _Marker(SimpleNamespace):
    args: tuple[str, ...]


class _Item:
    def __init__(self, nodeid: str, *specs: str, quote: str | None = SAID) -> None:
        self.nodeid = nodeid
        self._markers = {
            "spec": [_Marker(args=(spec,)) for spec in specs],
            "proves": [_Marker(args=(quote,))] if specs and quote is not None else [],
        }

    def iter_markers(self, name: str) -> list[_Marker]:
        return self._markers[name]


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    specs = tmp_path / "specs.json"
    text = f"The mode is stored once. {SAID}, until a person\n  presses Continue."
    specs.write_text(json.dumps({KNOWN: {"kind": "SPEC", "title": "t", "content": text, "version": "1"}}))
    monkeypatch.setattr(spec_check, "SPECS", specs)
    monkeypatch.setattr(spec_check, "UI_SOURCE", tmp_path / "ui")
    return SimpleNamespace(specs=specs, ui=tmp_path / "ui")


def _check(*items: _Item) -> None:
    spec_check.pytest_collection_modifyitems(list(items))  # type: ignore[arg-type]


@pytest.mark.unit
class TestSpecCheck:
    @pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
    @pytest.mark.proves("The run fails before any test starts when a test names no approved record")
    def test_accepts_a_test_that_names_an_approved_record_and_quotes_it(self, files: SimpleNamespace) -> None:
        _check(
            _Item("tests/a.py::test_new", KNOWN),
            _Item("tests/a.py::test_new", KNOWN, quote="a STOPPED task stays stopped until a person presses continue"),
        )

    @pytest.mark.parametrize(
        ("item", "reason"),
        [
            (_Item("tests/a.py::test_new"), "names no spec"),
            (_Item("tests/a.py::test_new", "not-a-record"), "is not in specs.json"),
            (_Item("tests/a.py::test_new", KNOWN.upper()), "is not in specs.json"),  # ids match exactly
            (_Item("tests/a.py::test_new", f" {KNOWN}"), "is not in specs.json"),
            (_Item("tests/a.py::test_new", ""), "is not in specs.json"),
            (_Item("tests/a.py::test_new", KNOWN, quote=None), "quotes no sentence of its record"),
            (_Item("tests/a.py::test_new", KNOWN, quote="A stopped task starts again"), "its record does not say"),
            (_Item("tests/a.py::test_new", KNOWN, quote="topped task stays stopped"), "its record does not say"),
            (_Item("tests/a.py::test_new", KNOWN, quote="stays stopped"), "fewer than 4 words"),
        ],
    )
    @pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
    @pytest.mark.proves("The run fails before any test starts when a test names no approved record")
    def test_refuses_every_test_that_evidences_no_approved_record(
        self, files: SimpleNamespace, item: _Item, reason: str
    ) -> None:
        with pytest.raises(pytest.UsageError, match=re.escape(reason)):
            _check(item)

    @pytest.mark.parametrize(
        ("above", "reason"),
        [
            (f"// Spec: {KNOWN}\n  // Proves: {SAID}", None),
            ("", "names no spec"),
            (f"// Spec: {KNOWN}\n  // Proves: {SAID}\n  const x = 1;", "names no spec"),  # not right above the test
            (f"// Spec: {KNOWN}", "quotes no sentence of its record"),
            (
                f"// Spec: {KNOWN}\n  // Proves: A stopped task starts again",
                "quotes a sentence its record does not say",
            ),
        ],
    )
    @pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
    @pytest.mark.proves("holds for the UI tests too")
    def test_a_ui_test_follows_the_same_rule(self, files: SimpleNamespace, above: str, reason: str | None) -> None:
        files.ui.mkdir()
        (files.ui / "a.test.ts").write_text(
            f'describe("a", () => {{\n  {above}\n  it("stays stopped", () => {{}});\n}});\n'
        )
        if reason is None:
            _check()
            return
        with pytest.raises(pytest.UsageError, match=re.escape(f"ui/src/a.test.ts::stays stopped: {reason}")):
            _check()

    @pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
    @pytest.mark.proves("The run fails before any test starts when a test names no approved record")
    def test_refuses_everything_when_the_snapshot_is_missing(self, files: SimpleNamespace) -> None:
        files.specs.unlink()
        with pytest.raises(pytest.UsageError, match=r"is not in specs\.json"):
            _check(_Item("tests/a.py::test_new", KNOWN))
