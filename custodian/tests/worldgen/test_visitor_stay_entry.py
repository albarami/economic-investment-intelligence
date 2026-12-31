"""Disabled stay entry, using invented export labels and values only."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
import yaml
from custodian.tests.worldgen.test_computed_run import checked, pair
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration import computed
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.calibration.visitor_stay import VISITOR_STAY, visitor_stay
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed

MONTHS = tuple(f"Invented-{letter}" for letter in "abcdefghijkl")
GUESTS = "Invented guests (a+b)"
NIGHTS = "Invented nights [x]"


def labels():
    return {"months": list(MONTHS), "guests_label": GUESTS, "nights_label": NIGHTS}


def reviewed(value=None):
    return json.dumps(labels() if value is None else value).encode()


def stay_files(months=MONTHS, *, guests=2, nights=5):
    rows = [
        {
            "month": month,
            "month_ar": "Invented translation",
            "year": f"2035 {label}",
            "sn": "Invented serial",
            "value": value,
        }
        for label, value in ((GUESTS, guests), (NIGHTS, nights))
        for month in months
    ]
    entry, public = pair(
        VISITOR_STAY.source_keys[0], source="hotel_ext", body=json.dumps(rows).encode()
    )
    entry = replace(
        entry,
        columns=(
            ("month", "string"),
            ("month_ar", "string"),
            ("year", "string"),
            ("sn", "string"),
            ("value", "number"),
        ),
    )
    return ((entry, public),)


def test_row_ready_but_off():
    assert computed.COMPUTED == ()
    assert VISITOR_STAY.key == "mob.visitor_stay_nights"
    assert VISITOR_STAY.source_keys == (
        "hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month",
    )
    assert VISITOR_STAY.source_ids == ("hotel_ext",)
    assert VISITOR_STAY.version == "v1"
    assert VISITOR_STAY.unit == "nights per guest"
    assert VISITOR_STAY.result == "number"
    assert VISITOR_STAY.needs_complete_years is False
    manifest = {
        VISITOR_STAY.key: {
            "status": "ANCHORED",
            "computed_by": VISITOR_STAY.computed_by,
            "computed_version": "v1",
            "source_keys": list(VISITOR_STAY.source_keys),
            "source_ids": ["hotel_ext"],
            "unit": "nights per guest",
            "rule": "Invented export with reviewed labels.",
        }
    }
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(yaml.safe_dump(manifest).encode(), ())
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(checked(VISITOR_STAY), stay_files(), {}, ())


def test_adapter_and_handed_table():
    # Twelve invented months: 60 guest nights / 24 guests = 5/2 nights/guest.
    assert visitor_stay(stay_files(), (), reviewed()) == Fraction(5, 2)
    result = run_computed(
        checked(VISITOR_STAY),
        stay_files(),
        {VISITOR_STAY.computed_by: reviewed()},
        (VISITOR_STAY,),
    )[0]
    assert result.value == Fraction(5, 2)
    assert result.record.unit == "nights per guest"


@pytest.mark.parametrize(
    "body", [None, b"", b"[]", b"null", b"{", b"{}", b'{"months":[],"months":[]}']
)
def test_reviewed_bytes_required(body):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), body)


@pytest.mark.parametrize(
    "field,value",
    [
        ("months", []),
        ("months", list(MONTHS[:-1])),
        ("months", [*MONTHS[:-1], MONTHS[0]]),
        ("months", "invented"),
        ("months", [*MONTHS[:-1], None]),
        ("months", [*MONTHS[:-1], ""]),
        ("guests_label", ""),
        ("guests_label", None),
        ("nights_label", ""),
        ("nights_label", None),
        ("nights_label", GUESTS),
        ("extra", "invented"),
    ],
)
def test_reviewed_closed_form(field, value):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), reviewed({**labels(), field: value}))


@pytest.mark.parametrize("field", ["months", "guests_label", "nights_label"])
def test_reviewed_fields_required(field):
    value = labels()
    del value[field]
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), reviewed(value))


def test_month_outside_reviewed_list_refuses():
    months = (*MONTHS[:-1], "Invented foreign month")
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$"):
        visitor_stay(stay_files(months), (), reviewed())


@pytest.mark.parametrize("field", ["guests_label", "nights_label"])
def test_measure_labels_have_no_default(field):
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$"):
        visitor_stay(
            stay_files(), (), reviewed({**labels(), field: "Other invented measure"})
        )


@pytest.mark.parametrize(
    "files,years",
    [
        ((), ()),
        (stay_files() * 2, ()),
        (stay_files(), (2035,)),
        ([], ()),
        ((None,), ()),
    ],
)
def test_adapter_closed_call(files, years):
    with pytest.raises(ValueError, match=r"^STAY_INPUT$"):
        visitor_stay(files, years, reviewed())


def test_stay_failure_is_sanitized_by_runner():
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FUNCTION$") as caught:
        run_computed(checked(VISITOR_STAY), stay_files(), {}, (VISITOR_STAY,))
    assert caught.value.__cause__ is caught.value.__context__ is None


@given(st.integers(1, 10**9), st.integers(1, 100))
def test_stay_ratio_is_invariant_under_count_scaling(guests, multiplier):
    assert visitor_stay(
        stay_files(guests=guests, nights=3 * guests), (), reviewed()
    ) == Fraction(3)
    assert visitor_stay(
        stay_files(guests=guests * multiplier, nights=3 * guests * multiplier),
        (),
        reviewed(),
    ) == Fraction(3)


def test_reviewed_requires_bytes_even_for_valid_json_text():
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), reviewed().decode())


def test_complete_years_are_unwanted():
    with pytest.raises(ValueError, match=r"^STAY_INPUT$"):
        visitor_stay(stay_files(), (2035,), reviewed())
