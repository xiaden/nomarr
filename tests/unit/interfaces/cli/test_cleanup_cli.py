"""The ``cleanup`` CLI command prints what it removed, zeros included, and succeeds."""

from __future__ import annotations

from argparse import Namespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.interfaces.cli.commands.cleanup_cli import cmd_cleanup

pytestmark = [pytest.mark.unit, pytest.mark.mocked]


@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.parametrize("removed", [4, 0])
@pytest.mark.proves("Every count an operation can produce is reported, zeros included")
def test_cleanup_prints_the_count_and_exits_zero_even_when_nothing_was_removed(removed: int) -> None:
    service = MagicMock()
    service.cleanup_orphaned_entities.return_value = {"removed_tags": removed}
    with (
        patch("nomarr.interfaces.cli.commands.cleanup_cli.get_metadata_service", return_value=service),
        patch("nomarr.interfaces.cli.commands.cleanup_cli.InfoPanel.show") as show,
        patch("nomarr.interfaces.cli.commands.cleanup_cli.print_error") as error,
    ):
        exit_code = cmd_cleanup(Namespace())

    assert exit_code == 0
    error.assert_not_called()
    assert f"removed_tags:[/bold] {removed}" in show.call_args.args[1]
