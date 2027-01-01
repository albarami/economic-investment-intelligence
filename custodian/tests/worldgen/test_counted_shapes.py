"""Counted closed shapes on invented files only; nothing activates production."""

import json
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.worldgen.test_computed_entries import row
from custodian.tests.worldgen.test_computed_run import checked, execute, pair
from custodian.tests.worldgen.test_input_record import ROOTS
from custodian.tests.worldgen.test_input_record_computed import build
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.computed import (
    COMPUTED,
    NO_SHAPE,
    CountedShapes,
)
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed
from eii_custodian.worldgen.input_record import from_bytes, to_bytes
from eii_custodian.worldgen.sealed import canonical, sha256

SPEC = CountedShapes(
    "invented_groups",
    ("empty", "single", "pooled"),
    "invented_hours",
    ("early", "late"),
    "venues",
    2,
)
SHAPE = (("early", Fraction(1, 4)), ("late", Decimal("0.75")))
VALUE = (("empty", 0, NO_SHAPE), ("single", 1, NO_SHAPE), ("pooled", 2, SHAPE))


def declared(spec=SPEC, *, function=None):
    return replace(
        row(),
        result=spec,
        unit="dimensionless_share",
        function=(lambda *args: VALUE) if function is None else function,
    )


def run(value=VALUE, *, spec=SPEC):
    item = declared(spec, function=lambda *args: value)
    return run_computed(
        checked(item),
        (pair(), pair("invented_second")),
        {},
        (item,),
    )[0]


def refusal(value, code, *, spec=SPEC):
    with pytest.raises(ComputedRunError, match=f"^{code}$") as caught:
        run(value, spec=spec)
    assert caught.value.args == (code,)
    assert caught.value.__cause__ is caught.value.__context__ is None
    return caught.value


def test_declaration_is_inert_frozen_and_slotted():
    assert COMPUTED == ()
    assert [field.name for field in fields(SPEC)] == [
        "index",
        "members",
        "parts_index",
        "parts",
        "counted",
        "least",
    ]
    assert not hasattr(SPEC, "__dict__")
    with pytest.raises(FrozenInstanceError):
        SPEC.least = 3
    assert NO_SHAPE == "no_shape" and type(NO_SHAPE) is str
    # Validation belongs to the runner, never the declaration constructor.
    assert replace(SPEC, least=False).least is False


def test_manifest_accepts_new_kind_without_calling_it():
    def must_not_call(*args):
        pytest.fail("manifest called a function")

    item = declared(function=must_not_call)
    assert checked(item).computed_entries[0].key == item.key


def test_count_zero_keeps_word():
    assert run().value[0] == ("empty", 0, NO_SHAPE)


def test_count_one_keeps_word():
    assert run().value[1] == ("single", 1, NO_SHAPE)


def test_least_count_has_shape():
    assert run().value[2] == ("pooled", 2, SHAPE)


def test_all_members_preserved():
    assert tuple(member[0] for member in run().value) == SPEC.members


def test_count_one_with_shape_refuses():
    refusal((VALUE[0], ("single", 1, SHAPE), VALUE[2]), "COMPUTED_COUNT")


def test_count_two_with_word_refuses():
    refusal((*VALUE[:2], ("pooled", 2, NO_SHAPE)), "COMPUTED_COUNT")


@pytest.mark.parametrize(
    "count",
    [True, False, -1, 1.0, Decimal(1), Fraction(1), "1", None],
    ids=["true", "false", "negative", "float", "decimal", "fraction", "text", "null"],
)
def test_wrong_count_refuses(count):
    refusal((VALUE[0], ("single", count, NO_SHAPE), VALUE[2]), "COMPUTED_COUNT")


class Text(str):
    pass


@pytest.mark.parametrize(
    "shape",
    [None, (), 0, "absent", "no_shapes", "No_Shape", " no_shape", Text(NO_SHAPE)],
)
def test_only_exact_word_counts_as_absence(shape):
    refusal((VALUE[0], ("single", 1, shape), VALUE[2]), "COMPUTED_SHAPE")


@pytest.mark.parametrize(
    "kind,code", [("number", "COMPUTED_NUMBER"), ("shape", "COMPUTED_SHAPE")]
)
def test_word_refuses_in_old_result_kinds(kind, code):
    with pytest.raises(ComputedRunError, match=f"^{code}$"):
        execute(NO_SHAPE, shape=kind == "shape")


@pytest.mark.parametrize(
    "value",
    [
        NO_SHAPE,
        2,
        SHAPE,
        [],
        (),
        VALUE[:2],
        (*VALUE, VALUE[0]),
        (("empty", 0), *VALUE[1:]),
        (["empty", 0, NO_SHAPE], *VALUE[1:]),
        ((None, 0, NO_SHAPE), *VALUE[1:]),
        (("foreign", 0, NO_SHAPE), *VALUE[1:]),
    ],
)
def test_wrong_outer_shape_refuses(value):
    refusal(value, "COMPUTED_SHAPE")


def test_members_exchanged_refuse():
    refusal((VALUE[1], VALUE[0], VALUE[2]), "COMPUTED_SHAPE")


@pytest.mark.parametrize(
    "shape",
    [
        None,
        (),
        2,
        [],
        (SHAPE[0],),
        (*SHAPE, SHAPE[0]),
        (("early", 1, 2), SHAPE[1]),
        (["early", 1], SHAPE[1]),
        ((None, 1), SHAPE[1]),
        (SHAPE[0], SHAPE[0]),
    ],
)
def test_wrong_parts_shape_refuses(shape):
    refusal((*VALUE[:2], ("pooled", 2, shape)), "COMPUTED_SHAPE")


def test_parts_exchanged_refuse():
    refusal((*VALUE[:2], ("pooled", 2, tuple(reversed(SHAPE)))), "COMPUTED_SHAPE")


@pytest.mark.parametrize(
    "number",
    [True, 0.25, "0.25", None, Decimal("NaN"), Decimal("Infinity")],
    ids=["bool", "float", "text", "null", "nan", "infinity"],
)
def test_wrong_part_number_refuses(number):
    refusal(
        (*VALUE[:2], ("pooled", 2, (("early", number), SHAPE[1]))), "COMPUTED_NUMBER"
    )


def test_shape_numbers_need_not_sum_to_one():
    value = (*VALUE[:2], ("pooled", 2, (("early", -3), ("late", Fraction(7, 2)))))
    assert run(value).value == value


DECLARATION_FAULTS = (
    [
        {field: value}
        for field in ("index", "parts_index", "counted")
        for value in ("", " ", None, 1)
    ]
    + [
        {field: value}
        for field in ("members", "parts")
        for value in (
            (),
            ("same", "same"),
            (None,),
            ([],),
            ("",),
            (" ",),
            ["label"],
            "label",
        )
    ]
    + [{"least": value} for value in (0, -1, True, False, 2.0, "2", None)]
)


@pytest.mark.parametrize("change", DECLARATION_FAULTS)
def test_bad_declaration_refuses_before_any_call(change):
    calls = []
    good = replace(
        row(), key="test.alpha", function=lambda *args: calls.append("good") or 1
    )
    bad = declared(
        replace(SPEC, **change), function=lambda *args: calls.append("bad") or VALUE
    )
    manifest = replace(
        checked(bad),
        computed_entries=(
            checked(good).computed_entries[0],
            checked(bad).computed_entries[0],
        ),
    )
    try:
        with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$") as caught:
            run_computed(manifest, (pair(), pair("invented_second")), {}, (good, bad))
    finally:
        assert calls == []
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_digest_canonical_form():
    expected = {
        "unit": "dimensionless_share",
        "index": "invented_groups",
        "parts_index": "invented_hours",
        "counted": "venues",
        "parts": ["early", "late"],
        "least": 2,
        "members": [
            ["empty", "0", "no_shape"],
            ["single", "1", "no_shape"],
            ["pooled", "2", [["early", ["1", "4"]], ["late", ["3", "4"]]]],
        ],
    }
    assert run().record.result_sha256 == sha256(canonical(expected))


def test_two_counts_two_digests():
    assert (
        run().record.result_sha256
        != run((*VALUE[:2], ("pooled", 3, SHAPE))).record.result_sha256
    )


def test_two_least_values_two_digests():
    value = (("empty", 0, NO_SHAPE), ("single", 0, NO_SHAPE), ("pooled", 2, SHAPE))
    assert (
        run(value).record.result_sha256
        != run(value, spec=replace(SPEC, least=1)).record.result_sha256
    )


@pytest.mark.parametrize(
    "change",
    [{"index": "other_groups"}, {"parts_index": "other_hours"}, {"counted": "records"}],
)
def test_declared_labels_are_in_digest(change):
    assert (
        run().record.result_sha256
        != run(spec=replace(SPEC, **change)).record.result_sha256
    )


@pytest.mark.parametrize(
    "parts", [tuple(reversed(SPEC.parts)), ("other_early", "late")]
)
def test_parts_are_in_the_digest_without_a_shape(parts):
    value = tuple((member, 0, NO_SHAPE) for member in SPEC.members)
    assert (
        run(value).record.result_sha256
        != run(value, spec=replace(SPEC, parts=parts)).record.result_sha256
    )


def test_old_digests_from_base():
    assert (
        execute(Fraction(5, 2)).record.result_sha256
        == "db53f13a85ae165fe2c5f95907bb74681a964e8a664693c69095db564c14c022"
    )
    assert (
        execute((("first", 1), ("second", 2)), shape=True).record.result_sha256
        == "f087cbb49de5ba797dba873011d470fd74409a1c3602206c7a653e8fdc01b06d"
    )


def test_result_is_immutable_and_repr_hides_every_value():
    result = run()
    assert result.value == VALUE
    with pytest.raises(FrozenInstanceError):
        result.value = ()
    assert repr(result) == "ComputedResult()"
    assert repr(result.record) == "ComputedEntryRecord()"


def test_refusal_text_hides_member_count_and_chain():
    error = refusal((VALUE[0], ("single", 1, SHAPE), VALUE[2]), "COMPUTED_COUNT")
    assert str(error) == "COMPUTED_COUNT"
    assert str(ComputedRunError("invented_member")) == "COMPUTED_DECLARATION"


@settings(deadline=None)
@given(st.integers(min_value=1, max_value=30), st.integers(min_value=0, max_value=60))
def test_presence_matches_threshold_property(least, count):
    shape = NO_SHAPE if count < least else SHAPE
    spec = replace(SPEC, members=("invented",), least=least)
    value = (("invented", count, shape),)
    assert run(value, spec=spec).value == value
    wrong = SHAPE if shape == NO_SHAPE else NO_SHAPE
    refusal((("invented", count, wrong),), "COMPUTED_COUNT", spec=spec)


def test_invented_case_manifest_runner_input_record():
    def method(files, complete_years, reviewed):
        assert complete_years == () and reviewed is None
        counts = json.loads(files[0][1].payload)
        # Invented pooled bins: (1 + 1, 2 + 4) = (2, 6); total 8.
        # Thus early=2/8=1/4, late=6/8=3/4; counts 0,1 have no shape.
        return tuple(
            (
                member,
                count,
                NO_SHAPE
                if count < 2
                else (("early", Fraction(2, 8)), ("late", Fraction(6, 8))),
            )
            for member, count in zip(SPEC.members, counts, strict=True)
        )

    item = declared(function=method)
    files = (pair(body=b"[0,1,2]"), pair("invented_second"))
    result = run_computed(checked(item), files, {}, (item,))[0]
    assert result.value == VALUE
    record = build(
        public_files=tuple(
            (f"/public/{entry.key}", public.sha256) for entry, public in files
        ),
        computed_entries=(result.record,),
    )
    body = to_bytes(record)
    assert to_bytes(from_bytes(body, roots=ROOTS)) == body
    encoded = json.loads(body)["computed_entries"][0]
    assert encoded["result_sha256"] == result.record.result_sha256
    assert encoded["sources"][0]["sha256"] == files[0][1].sha256
    assert "value" not in encoded and "no_shape" not in body.decode()


def test_large_count_remains_exact_in_digest():
    count = 10**5000
    spec = replace(SPEC, members=("invented",))
    value = (("invented", count, SHAPE),)
    result = run(value, spec=spec)
    assert result.value == value
    expected = {
        "unit": "dimensionless_share",
        "index": spec.index,
        "parts_index": spec.parts_index,
        "counted": "venues",
        "parts": ["early", "late"],
        "least": 2,
        "members": [
            [
                "invented",
                "1" + "0" * 5000,
                [["early", ["1", "4"]], ["late", ["3", "4"]]],
            ]
        ],
    }
    assert result.record.result_sha256 == sha256(canonical(expected))


def test_declared_member_and_part_order_stays_in_digest():
    spec = replace(
        SPEC, members=tuple(reversed(SPEC.members)), parts=tuple(reversed(SPEC.parts))
    )
    value = (("pooled", 2, tuple(reversed(SHAPE))), VALUE[1], VALUE[0])
    assert run(value, spec=spec).value == value
    assert run(value, spec=spec).record.result_sha256 != run().record.result_sha256


def test_part_order_alone_stays_in_digest():
    spec = replace(SPEC, parts=tuple(reversed(SPEC.parts)))
    value = (*VALUE[:2], ("pooled", 2, tuple(reversed(SHAPE))))
    assert run(value, spec=spec).value == value
    assert run(value, spec=spec).record.result_sha256 != run().record.result_sha256


@given(
    st.integers(min_value=-100, max_value=100), st.integers(min_value=1, max_value=100)
)
def test_equal_exact_shapes_have_identical_digest(numerator, denominator):
    exact = Fraction(numerator, denominator)
    alternate = Fraction(numerator * 2, denominator * 2)
    first = (*VALUE[:2], ("pooled", 2, (("early", exact), ("late", Decimal("0.75")))))
    second = (
        *VALUE[:2],
        ("pooled", 2, (("early", alternate), ("late", Fraction(3, 4)))),
    )
    assert run(first).record.result_sha256 == run(second).record.result_sha256
