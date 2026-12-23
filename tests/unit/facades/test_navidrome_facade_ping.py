"""Navidrome facade: connection test and template list."""

from unittest.mock import MagicMock

import pytest

from nomarr.facades.navidrome import NavidromeFacade


def _facade(client: MagicMock) -> NavidromeFacade:
    facade = NavidromeFacade(MagicMock(), MagicMock(), MagicMock())
    facade._get_client = MagicMock(return_value=client)  # type: ignore[method-assign]
    return facade


@pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
def test_ping_reports_failure_when_client_answers_false() -> None:
    ok, message = _facade(MagicMock(ping=MagicMock(return_value=False))).ping()
    assert not ok
    assert message


@pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
def test_ping_reports_success_when_client_answers_true() -> None:
    assert _facade(MagicMock(ping=MagicMock(return_value=True))).ping() == (True, "")


@pytest.mark.spec("20261221-073412-the-subsonic-client-answers-ping-with-a-boolean-and-raises-subsonicapier")
def test_template_summary_builds_items_from_the_real_summary() -> None:
    result = _facade(MagicMock()).get_template_summary()
    assert result.templates
    assert all(t.template_id and t.name for t in result.templates)
