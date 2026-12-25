"""The cut-offs of one label are checked before they are kept."""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.parametrize(
    "values",
    [
        {"loose": 0.8, "regular": 0.7, "strict": 0.9},
        {"loose": 0.5, "regular": 0.6},
        {"loose": 0.5, "regular": 0.6, "strict": 1.2},
        {"loose": 0, "regular": 0.6, "strict": 0.7},
        {"loose": 0.5, "regular": 0.6, "strict": 0.7, "max_std_any": 0.2},
    ],
)
def test_invalid_cut_offs_are_rejected(values: dict[str, float]) -> None:
    with pytest.raises(ValueError):
        TierCutoffs.from_dict(values)
