"""Source swap identifier protection includes filename-shaped metadata."""

from pathlib import Path

import pytest
from custodian.tests.mobility_swap_fixtures import swap_request
from custodian.tests.test_mobility_swap import _digits, _identifier_request

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.swap import inject_movement_swap


@pytest.mark.parametrize("length", [8, 11])
@pytest.mark.parametrize("arabic", [False, True])
def test_movement_source_file_identity_refuses_identifier_runs(
    tmp_path: Path, length: int, arabic: bool
) -> None:
    """Screen identifier runs inside a source label before creating output."""
    filename = f"SYN-input-{_digits(length, arabic=arabic)}.csv"
    request = _identifier_request(swap_request(tmp_path), "source_id", filename)
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        inject_movement_swap(request)
    assert not request.output.exists()
