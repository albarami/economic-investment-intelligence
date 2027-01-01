"""Further-table admission requires every requested mount before inspecting bytes."""

from __future__ import annotations

import pytest
from custodian.tests.worldgen.further_support import Recorded
from custodian.tests.worldgen.test_further_tables import (
    ALL,
    ROLE,
    _declared,
    _handed,
    _load,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.values import CalibrationError


@given(
    mounts=st.sets(
        st.sampled_from(
            ("invented_tables", "invented_declaration", "invented_reference")
        ),
        min_size=2,
    )
)
def test_every_required_mount_is_held_before_any_handed_entry_is_inspected(
    mounts: set[str],
) -> None:
    tables = _handed(*ALL)
    declared = _declared(tables, *ALL)
    required = frozenset(mounts)
    complete = _load(tables, declared, SandboxGrant(required, ROLE), mounts=required)
    assert complete.gender.status == "drawn"
    for missing in sorted(required):
        seen: list[str] = []
        grant = SandboxGrant(required - {missing}, ROLE)
        with pytest.raises(CalibrationError, match=r"^sandbox_refused$") as caught:
            _load(Recorded(tables, seen), declared, grant, mounts=required)
        assert caught.value.args == ("sandbox_refused",)
        assert seen == []
