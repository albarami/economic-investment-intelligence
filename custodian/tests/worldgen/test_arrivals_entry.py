"""Arrivals stay a flow with five open conditions; invented calls only."""

import pytest
from custodian.tests.worldgen.test_venue_hours_entry import files_for, manifest_bytes

from eii_custodian.worldgen.calibration import arrivals_entry, computed, public_entries
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed


@pytest.mark.parametrize(
    "files,years,reviewed",
    [
        ((), (), None),
        (None, None, None),
        ("SYN-file", "SYN-year", "SYN-list"),
        ((), (2031,), b"SYN-list"),
    ],
)
def test_every_call_refuses(files, years, reviewed):
    with pytest.raises(ValueError, match=r"^public_arrivals_open$") as caught:
        arrivals_entry.visitor_arrivals(files, years, reviewed)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert repr(caught.value) == "ValueError('public_arrivals_open')"


def test_complete_call_also_refuses_without_reading():
    class Unreadable:
        def __iter__(self):
            pytest.fail("arrivals inspected a file")

    with pytest.raises(ValueError, match=r"^public_arrivals_open$"):
        arrivals_entry.visitor_arrivals(
            files_for(source="visitors_markets"), (), b"SYN-reviewed"
        )
    with pytest.raises(ValueError, match=r"^public_arrivals_open$"):
        arrivals_entry.visitor_arrivals(Unreadable(), (), None)


def test_five_open_points_in_order():
    assert arrivals_entry.OPEN_POINTS == (
        ("M1", "source, table and period"),
        ("M2", "unit"),
        ("M3", "area, length of stay and trips for each arrival"),
        ("M4", "rule joining the two halves"),
        ("M5", "wiring into presence and flow split"),
    )


def test_arrivals_manifest_runner_and_off():
    row = public_entries.PUBLIC_ENTRIES[-1]
    assert row.key == "mob.split_anchor.visitor_arrivals"
    assert row.computed_by == "visitor_arrivals"
    assert row.function is arrivals_entry.visitor_arrivals
    assert row.source_keys == ("visitors_markets",) and row.source_ids == ("S37",)
    assert row.unit == "arrivals" and row.result == "number"
    assert row.version == "v1" and row.needs_complete_years is False
    assert row.file_keys == ()
    files = files_for(source="visitors_markets")
    body = manifest_bytes(
        row.key, "visitor_arrivals", "visitors_markets", "S37", "arrivals"
    )
    checked = validate_manifest(body, (files[0][1],), public_entries.PUBLIC_ENTRIES)
    assert checked.computed_entries[0].key == row.key
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FUNCTION$") as caught:
        run_computed(checked, files, {}, public_entries.PUBLIC_ENTRIES)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert computed.COMPUTED == ()
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(body, (files[0][1],))
