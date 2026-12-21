"""The spec check stops any test that evidences no approved record."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
import spec_check

if TYPE_CHECKING:
    from pathlib import Path

KNOWN = "20261221-000000-a-known-record"


class _Marker(SimpleNamespace):
    args: tuple[str, ...]


class _Item:
    def __init__(self, nodeid: str, *specs: str) -> None:
        self.nodeid = nodeid
        self._markers = [_Marker(args=(spec,)) for spec in specs]

    def iter_markers(self, name: str) -> list[_Marker]:
        return self._markers if name == "spec" else []


def _config(mode: str = "check") -> SimpleNamespace:
    return SimpleNamespace(getoption=lambda _option: mode)


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    specs = tmp_path / "specs.json"
    baseline = tmp_path / "spec_baseline.txt"
    specs.write_text(json.dumps({KNOWN: {"kind": "SPEC", "title": "t", "version": "1"}}))
    baseline.write_text("# header\ntests/a.py::test_old\ntests/b.py::test_gone\n")
    monkeypatch.setattr(spec_check, "SPECS", specs)
    monkeypatch.setattr(spec_check, "BASELINE", baseline)
    return SimpleNamespace(specs=specs, baseline=baseline)


def _check(*items: _Item, mode: str = "check") -> None:
    spec_check.pytest_collection_modifyitems(_config(mode), list(items))  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.spec("20261221-012943-the-test-run-fails-when-a-test-evidences-no-approved-record")
class TestSpecCheck:
    def test_accepts_a_test_naming_an_approved_record_and_a_baselined_untagged_test(
        self, files: SimpleNamespace
    ) -> None:
        _check(
            _Item("tests/a.py::test_new", KNOWN),
            _Item("tests/a.py::test_old"),
            _Item("tests/a.py::test_old[param-1]"),  # parameters share their function's line
        )

    @pytest.mark.parametrize(
        ("item", "reason"),
        [
            (_Item("tests/a.py::test_new"), "names no spec"),
            (_Item("tests/a.py::test_new", "20261221-999999-not-a-record"), "is not in specs.json"),
            (_Item("tests/a.py::test_new", KNOWN.upper()), "is not in specs.json"),  # ids match exactly
            (_Item("tests/a.py::test_new", f" {KNOWN}"), "is not in specs.json"),
            (_Item("tests/a.py::test_new", ""), "is not in specs.json"),
            (_Item("tests/a.py::test_old", KNOWN), "still in spec_baseline.txt"),  # tagged: must leave the baseline
            (_Item("tests/a.py::test_old_too"), "names no spec"),  # a look-alike of a baselined name
        ],
    )
    def test_refuses_every_test_that_evidences_no_approved_record(
        self, files: SimpleNamespace, item: _Item, reason: str
    ) -> None:
        with pytest.raises(pytest.UsageError, match=re.escape(reason)):
            _check(item)

    def test_refuses_everything_when_the_snapshot_is_missing(self, files: SimpleNamespace) -> None:
        files.specs.unlink()
        with pytest.raises(pytest.UsageError, match=r"is not in specs\.json"):
            _check(_Item("tests/a.py::test_new", KNOWN))

    def test_prune_only_removes_lines_and_never_adds(self, files: SimpleNamespace) -> None:
        _check(
            _Item("tests/a.py::test_old", KNOWN),  # now tagged: removed
            _Item("tests/a.py::test_untagged_new"),  # untagged but never baselined: not added
            mode="prune",
        )
        lines = [line for line in files.baseline.read_text().splitlines() if not line.startswith("#")]
        assert lines == ["tests/b.py::test_gone"]  # b.py was not collected, so it cannot be judged

    def test_init_refuses_to_replace_an_existing_baseline(self, files: SimpleNamespace) -> None:
        before = files.baseline.read_text()
        with pytest.raises(pytest.UsageError, match="only shrinks"):
            _check(_Item("tests/a.py::test_new"), mode="init")
        assert files.baseline.read_text() == before
