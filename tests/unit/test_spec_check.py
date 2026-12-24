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


def _config(mode: str = "check") -> SimpleNamespace:
    return SimpleNamespace(getoption=lambda _option: mode)


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    specs = tmp_path / "specs.json"
    baseline = tmp_path / "spec_baseline.txt"
    proves = tmp_path / "proves_baseline.txt"
    text = f"The mode is stored once. {SAID}, until a person\n  presses Continue."
    specs.write_text(json.dumps({KNOWN: {"kind": "SPEC", "title": "t", "content": text, "version": "1"}}))
    baseline.write_text("# header\ntests/a.py::test_old\ntests/b.py::test_gone\n")
    proves.write_text("# header\ntests/a.py::test_old\ntests/a.py::test_unquoted\ntests/b.py::test_gone\n")
    monkeypatch.setattr(spec_check, "SPECS", specs)
    monkeypatch.setattr(spec_check, "BASELINE", baseline)
    monkeypatch.setattr(spec_check, "PROVES_BASELINE", proves)
    monkeypatch.setattr(spec_check, "UI_SOURCE", tmp_path / "ui")
    return SimpleNamespace(specs=specs, baseline=baseline, proves=proves, ui=tmp_path / "ui")


def _check(*items: _Item, mode: str = "check") -> None:
    spec_check.pytest_collection_modifyitems(_config(mode), list(items))  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
class TestSpecCheck:
    @pytest.mark.proves("Tests from before each part of the check are tolerated on lists that only shrink")
    def test_accepts_a_test_naming_an_approved_record_and_a_baselined_untagged_test(
        self, files: SimpleNamespace
    ) -> None:
        _check(
            _Item("tests/a.py::test_new", KNOWN),
            _Item("tests/a.py::test_old"),
            _Item("tests/a.py::test_old[param-1]"),  # parameters share their function's line
            _Item("tests/a.py::test_unquoted", KNOWN, quote=None),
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
            (_Item("tests/a.py::test_old", KNOWN), "still in spec_baseline.txt"),  # tagged: must leave the baseline
            (_Item("tests/a.py::test_old_too"), "names no spec"),  # a look-alike of a baselined name
            (_Item("tests/a.py::test_new", KNOWN, quote=None), "quotes no sentence of its record"),
            (_Item("tests/a.py::test_new", KNOWN, quote="A stopped task starts again"), "its record does not say"),
            (_Item("tests/a.py::test_new", KNOWN, quote="topped task stays stopped"), "its record does not say"),
            (_Item("tests/a.py::test_new", KNOWN, quote="stays stopped"), "fewer than 4 words"),
            (_Item("tests/a.py::test_unquoted", KNOWN), "still in proves_baseline.txt"),
        ],
    )
    @pytest.mark.proves("fails before any test runs if a collected test names no approved Large Luigi record")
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
    @pytest.mark.proves("The UI tests are held to the same rule wherever the UI source is present")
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

    @pytest.mark.proves("names one that is not an approved, active record")
    def test_refuses_everything_when_the_snapshot_is_missing(self, files: SimpleNamespace) -> None:
        files.specs.unlink()
        with pytest.raises(pytest.UsageError, match=r"is not in specs\.json"):
            _check(_Item("tests/a.py::test_new", KNOWN))

    @pytest.mark.proves("tolerated on lists that only shrink")
    def test_prune_only_removes_lines_and_never_adds(self, files: SimpleNamespace) -> None:
        _check(
            _Item("tests/a.py::test_old", KNOWN),  # now tagged: removed
            _Item("tests/a.py::test_untagged_new"),  # untagged but never baselined: not added
            _Item("tests/a.py::test_unquoted", KNOWN, quote=None),
            mode="prune",
        )
        lines = [line for line in files.baseline.read_text().splitlines() if not line.startswith("#")]
        assert lines == ["tests/b.py::test_gone"]  # b.py was not collected, so it cannot be judged
        lines = [line for line in files.proves.read_text().splitlines() if not line.startswith("#")]
        assert lines == ["tests/a.py::test_unquoted", "tests/b.py::test_gone"]

    @pytest.mark.proves("tolerated on lists that only shrink")
    def test_init_refuses_to_replace_an_existing_baseline(self, files: SimpleNamespace) -> None:
        before = files.baseline.read_text()
        with pytest.raises(pytest.UsageError, match="only shrink"):
            _check(_Item("tests/a.py::test_new"), mode="init")
        assert files.baseline.read_text() == before
