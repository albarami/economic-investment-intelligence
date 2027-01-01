"""Disabled stay entry, using invented export labels and values only."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
import yaml
from custodian.tests.worldgen.test_computed_run import checked, pair
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.series import stay_length
from eii_custodian.worldgen.calibration import computed
from eii_custodian.worldgen.calibration import visitor_stay as visitor_stay_module
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.calibration.visitor_stay import VISITOR_STAY, visitor_stay
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed

MONTHS = tuple(f"Invented-{letter}" for letter in "abcdefghijkl")
GUESTS = "Invented guests (a+b)"
NIGHTS = "Invented nights [x]"
WORDS = "Invented publisher counts guest nights of staying hotel guests."
PAGE = 7
DATE = "2035-06-15"
DIGEST = "a" * 64
YEAR = 2035
OTHER_SCRIPT_YEAR = "\u0662\u0660\u0663\u0665"
FULLWIDTH_A = "\uff41"
OTHER_SCRIPT_DATE = "\u0662\u0660\u0663\u0665-\u0660\u0666-\u0661\u0665"
OTHER_SCRIPT_PAGE = "\u0667"
FIGURE = 74125
LIST_FIELDS = (
    "months",
    "guests_label",
    "nights_label",
    "definition",
    "nights_from_year",
    "file_years",
    "description_years",
    "difference",
)
DEFINITION_FIELDS = ("words", "page", "date", "sha256")


def definition(**changes):
    value = {"words": WORDS, "page": PAGE, "date": DATE, "sha256": DIGEST}
    value.update(changes)
    return value


def labels(**changes):
    value = {
        "months": list(MONTHS),
        "guests_label": GUESTS,
        "nights_label": NIGHTS,
        "definition": definition(),
        "nights_from_year": None,
        "file_years": [YEAR, YEAR],
        "description_years": [YEAR, YEAR],
        "difference": None,
    }
    value.update(changes)
    return value


def reviewed(value=None):
    return json.dumps(labels() if value is None else value).encode()


def year_rows(year, *, guests=2, nights=5, months=MONTHS):
    return [
        {
            "month": month,
            "month_ar": "Invented translation",
            "year": f"{year} {label}",
            "sn": "Invented serial",
            "value": value,
        }
        for label, value in ((GUESTS, guests), (NIGHTS, nights))
        for month in months
    ]


def stay_files(months=MONTHS, *, guests=2, nights=5, rows=None):
    body_rows = year_rows(YEAR, guests=guests, nights=nights, months=months)
    if rows is not None:
        body_rows = rows
    entry, public = pair(
        VISITOR_STAY.file_keys[0],
        source="hotel_ext",
        body=json.dumps(body_rows).encode(),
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


def three_years(*, first_nights=2):
    return (
        year_rows(2033, guests=5, nights=first_nights)
        + year_rows(2034)
        + year_rows(2035)
    )


def closed(caught):
    error = caught.value
    text = f"{error!s}{error!r}{error.__cause__!r}{error.__context__!r}"
    assert error.__cause__ is error.__context__ is None
    assert str(FIGURE) not in text
    for year in ("2033", "2034", "2035"):
        assert year not in str(error)
        assert year not in repr(error)


def test_row_ready_but_off():
    assert computed.COMPUTED == ()
    assert VISITOR_STAY.key == "mob.visitor_stay_nights"
    assert VISITOR_STAY.source_keys == ("hotel_ext",)
    assert VISITOR_STAY.file_keys == (
        "hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month",
    )
    assert VISITOR_STAY.source_ids == ("hotel_ext",)
    assert VISITOR_STAY.version == "v2"
    assert VISITOR_STAY.unit == "nights per guest"
    assert VISITOR_STAY.result == "number"
    assert VISITOR_STAY.needs_complete_years is False
    manifest = {
        VISITOR_STAY.key: {
            "status": "ANCHORED",
            "computed_by": VISITOR_STAY.computed_by,
            "computed_version": "v2",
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


@pytest.mark.parametrize("field", LIST_FIELDS)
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


def test_an_earlier_year():
    files = stay_files(rows=three_years())
    span = labels(file_years=[2033, 2035], description_years=[2033, 2035])
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed(span))
    closed(caught)
    accepted = visitor_stay(files, (), reviewed({**span, "nights_from_year": 2034}))
    assert accepted == Fraction(5, 2)
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed({**span, "nights_from_year": 2033}))
    closed(caught)


def test_the_first_year_given():
    files = stay_files(rows=three_years())
    span = labels(
        file_years=[2033, 2035],
        description_years=[2033, 2035],
        nights_from_year=2033,
    )
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed(span))
    closed(caught)


def test_an_incomplete_year():
    incomplete = year_rows(2034, guests=5, nights=2, months=MONTHS[:-1])
    files = stay_files(rows=year_rows(2033) + incomplete)
    span = labels(file_years=[2033, 2034], description_years=[2033, 2034])
    assert visitor_stay(files, (), reviewed(span)) == Fraction(5, 2)
    complete = stay_files(rows=year_rows(2033) + year_rows(2034, guests=5, nights=2))
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(complete, (), reviewed(span))
    closed(caught)


def test_equal_numbers():
    files = stay_files(guests=5, nights=5)
    assert visitor_stay(files, (), reviewed()) == Fraction(1)


def test_the_file_is_the_one_described():
    files = stay_files(rows=year_rows(2034) + year_rows(2035))
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed())
    closed(caught)
    for wrong in ([2033, 2035], [2034, 2036]):
        with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
            visitor_stay(
                files,
                (),
                reviewed(labels(file_years=wrong, description_years=wrong)),
            )
        closed(caught)
    span = labels(file_years=[2034, 2035], description_years=[2034, 2035])
    assert visitor_stay(files, (), reviewed(span)) == Fraction(5, 2)


def test_the_latest_year_before_the_given_one():
    later = year_rows(2036, months=MONTHS[:-1])
    files = stay_files(rows=year_rows(2034) + year_rows(2035) + later)
    span = labels(
        file_years=[2034, 2036],
        description_years=[2034, 2036],
        nights_from_year=2036,
    )
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed(span))
    closed(caught)


@pytest.mark.parametrize(
    "words",
    [
        GUESTS,
        NIGHTS,
        f"  {GUESTS.upper()}  ",
        f"{GUESTS}{NIGHTS}",
        f"{GUESTS} {NIGHTS}",
        f"{NIGHTS}{GUESTS}",
        f"{NIGHTS} {GUESTS}",
        f"{GUESTS}\t{NIGHTS}",
        f"{NIGHTS}\n\n{GUESTS}",
        f"{GUESTS}\u00a0 {NIGHTS}",
        f"{GUESTS} / {NIGHTS}.",
        f"{GUESTS}, {NIGHTS}, {GUESTS}",
        " ".join(GUESTS),
        "   ",
        "-- / --",
    ],
)
def test_the_definition(words):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(
            stay_files(), (), reviewed(labels(definition=definition(words=words)))
        )


@pytest.mark.parametrize("turned", [False, True])
@pytest.mark.parametrize(
    "words", ["AB ABA", "ABA AB", "ab, aba, ab", "ABAB ABA", "ABA", "AB AB AB"]
)
def test_labels_that_begin_alike_define_nothing_either(words, turned):
    """No rest is left when one label ends inside the letters of the other."""
    guests, nights = ("ABA", "AB") if turned else ("AB", "ABA")
    rows = [
        {**row, "year": row["year"].replace(GUESTS, guests).replace(NIGHTS, nights)}
        for row in year_rows(YEAR)
    ]
    held = definition(words=words)
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(
            stay_files(rows=rows),
            (),
            reviewed(labels(guests_label=guests, nights_label=nights, definition=held)),
        )
    held = definition(words=words + " in the month")
    value = labels(guests_label=guests, nights_label=nights, definition=held)
    assert visitor_stay(stay_files(rows=rows), (), reviewed(value)) == Fraction(5, 2)


def test_the_labels_with_one_more_word_reach_the_second_reader():
    """The program refuses bare labels; whether words say enough is read by a maker."""
    words = f"{NIGHTS} of all {GUESTS} in the month"
    value = labels(definition=definition(words=words))
    assert visitor_stay(stay_files(), (), reviewed(value)) == Fraction(5, 2)


def _drop(field, nested=False):
    value = labels()
    if nested:
        held = dict(value["definition"])
        del held[field]
        value["definition"] = held
    else:
        del value[field]
    return reviewed(value)


def _blank(field, nested=False):
    value = labels()
    if nested:
        held = dict(value["definition"])
        held[field] = "" if field != "page" else 0
        value["definition"] = held
    elif field in {"months", "file_years", "description_years"}:
        value[field] = []
    elif field == "definition":
        value[field] = {}
    elif field == "nights_from_year":
        value[field] = ""
    elif field == "difference":
        value[field] = ""
        value["file_years"] = [2034, 2035]
        value["description_years"] = [2033, 2035]
    else:
        value[field] = ""
    return reviewed(value)


def _wrong_type(field, nested=False):
    value = labels()
    if nested:
        held = dict(value["definition"])
        held[field] = ["invented"] if field != "page" else "7"
        value["definition"] = held
    elif field in {"months", "file_years", "description_years", "definition"}:
        value[field] = "invented"
    elif field == "nights_from_year":
        value[field] = "2035"
    else:
        value[field] = 1
    return reviewed(value)


def _boolean_number(field, nested=False):
    value = labels()
    if nested:
        held = dict(value["definition"])
        held[field] = True
        value["definition"] = held
    elif field in {"file_years", "description_years"}:
        value[field] = [True, YEAR]
    elif field == "nights_from_year":
        value[field] = True
    else:
        value[field] = True
    return reviewed(value)


def _other_script(field, nested=False):
    value = labels()
    if nested:
        held = dict(value["definition"])
        held[field] = OTHER_SCRIPT_YEAR if field != "sha256" else FULLWIDTH_A * 64
        if field == "date":
            held[field] = OTHER_SCRIPT_DATE
        if field == "page":
            held[field] = OTHER_SCRIPT_PAGE
        if field == "words":
            held[field] = OTHER_SCRIPT_YEAR
        value["definition"] = held
    elif field in {"file_years", "description_years"}:
        value[field] = [OTHER_SCRIPT_YEAR, OTHER_SCRIPT_YEAR]
    elif field == "nights_from_year":
        value[field] = OTHER_SCRIPT_YEAR
    elif field == "months":
        value[field] = [OTHER_SCRIPT_YEAR, *MONTHS[1:]]
    else:
        value[field] = OTHER_SCRIPT_YEAR
    return reviewed(value)


def _doubled(field, nested=False):
    value = labels()
    text = json.dumps(value)
    if nested:
        inner = json.dumps(value["definition"])
        doubled = (
            inner[:-1] + f', "{field}": {json.dumps(value["definition"][field])}' + "}"
        )
        text = text.replace(inner, doubled, 1)
    else:
        text = text[:-1] + f', "{field}": {json.dumps(value[field])}' + "}"
    return text.encode()


NUMBER_FIELDS = frozenset(
    {"nights_from_year", "file_years", "description_years", "page"}
)
DIGIT_FIELDS = NUMBER_FIELDS | {"date", "sha256"}


def _faults_for(field):
    faults = [_drop, _blank, _wrong_type, _doubled]
    if field in NUMBER_FIELDS:
        faults.append(_boolean_number)
    if field in DIGIT_FIELDS:
        faults.append(_other_script)
    return faults


@pytest.mark.parametrize(
    "field,fault,nested",
    [(field, fault, False) for field in LIST_FIELDS for fault in _faults_for(field)]
    + [
        (field, fault, True)
        for field in DEFINITION_FIELDS
        for fault in _faults_for(field)
    ],
)
def test_each_field(field, fault, nested):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), fault(field, nested=nested))
    if nested and field == "date":
        with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
            visitor_stay(
                stay_files(),
                (),
                reviewed(labels(definition=definition(date="2035-02-31"))),
            )


@pytest.mark.parametrize(
    "change",
    [
        {
            "file_years": [2034, 2035],
            "description_years": [2034, 2035],
            "difference": "Invented settlement.",
        },
        {
            "file_years": [2035, 2035],
            "description_years": [2034, 2035],
            "difference": None,
        },
        {
            "file_years": [2035, 2035],
            "description_years": [2034, 2035],
            "difference": "   ",
        },
        {"file_years": [2035, 2034]},
        {"file_years": [2035]},
        {"nights_from_year": 2034},
        {"nights_from_year": 2036},
    ],
)
def test_the_years(change):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$"):
        visitor_stay(stay_files(), (), reviewed(labels(**change)))


def test_the_years_accept_a_settled_difference():
    span = labels(
        description_years=[2034, 2035],
        difference="Invented settlement of the two ranges.",
    )
    assert visitor_stay(stay_files(), (), reviewed(span)) == Fraction(5, 2)


def test_check_and_method_read_the_same_checked_bytes(monkeypatch):
    """The check and the method each read the rows once, from the same bytes."""
    parsed = []
    real_rows = stay_length._rows
    real_json = stay_length.json_body

    def rows_spy(entry, body):
        parsed.append(("rows", body))
        return real_rows(entry, body)

    def json_spy(body):
        parsed.append(("json", body))
        return real_json(body)

    monkeypatch.setattr(stay_length, "_rows", rows_spy)
    monkeypatch.setattr(stay_length, "json_body", json_spy)
    monkeypatch.setattr(visitor_stay_module, "_rows", rows_spy, raising=False)
    files = stay_files()
    entry, anchor = files[0]
    bad = replace(anchor, sha256="f" * 64)
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(((entry, bad),), (), reviewed())
    closed(caught)
    assert parsed == []
    parsed.clear()
    assert visitor_stay(files, (), reviewed()) == Fraction(5, 2)
    bodies = {body for _, body in parsed}
    assert bodies == {anchor.payload}
    assert [kind for kind, _ in parsed].count("rows") == 2


def test_closed_codes():
    rows = year_rows(2033, guests=FIGURE, nights=2) + year_rows(2034) + year_rows(2035)
    files = stay_files(rows=rows)
    span = labels(file_years=[2033, 2035], description_years=[2033, 2035])
    with pytest.raises(ValueError, match=r"^STAY_FUNCTION$") as caught:
        visitor_stay(files, (), reviewed(span))
    closed(caught)
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$") as caught:
        visitor_stay(
            stay_files(), (), reviewed(labels(definition=definition(page=True)))
        )
    assert caught.value.__cause__ is caught.value.__context__ is None
    with pytest.raises(ValueError, match=r"^STAY_INPUT$") as caught:
        visitor_stay((), (), reviewed())
    assert caught.value.__cause__ is caught.value.__context__ is None


@given(
    st.integers(1, 40),
    st.integers(0, 40),
    st.integers(1, 40),
    st.integers(0, 40),
)
def test_property_latest_complete_year_ratio(early_guests, early_extra, guests, extra):
    early_nights = early_guests + early_extra
    nights = guests + extra
    rows = year_rows(2034, guests=early_guests, nights=early_nights) + year_rows(
        2035, guests=guests, nights=nights
    )
    span = labels(file_years=[2034, 2035], description_years=[2034, 2035])
    assert visitor_stay(stay_files(rows=rows), (), reviewed(span)) == Fraction(
        nights, guests
    )


@pytest.mark.parametrize(
    "change",
    [
        {"file_years": [999, 2035], "description_years": [999, 2035]},
        {"file_years": [2035, 10000], "description_years": [2035, 10000]},
        {"description_years": [2035, 2034], "difference": "Invented difference."},
    ],
)
def test_a_year_of_other_length_or_a_span_turned_round_refuses(change):
    with pytest.raises(ValueError, match=r"^STAY_REVIEWED$") as caught:
        visitor_stay(stay_files(), (), reviewed(labels(**change)))
    closed(caught)
