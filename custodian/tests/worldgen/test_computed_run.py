"""Invented computations, verified files and value-free provenance only."""

import json
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from fractions import Fraction

import pytest
import yaml
from custodian.tests.test_publicdata_behaviour import _entry
from custodian.tests.worldgen.test_computed_entries import ENTRY, row
from custodian.tests.worldgen.test_sealed_world_manifest import anchor
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.manifest import Manifest, validate_manifest
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed
from eii_custodian.worldgen.input_record import (
    CALIBRATION_ROLES,
    build_identity,
    to_bytes,
)
from eii_custodian.worldgen.sealed import canonical, sha256


def pair(key="invented_first", *, source=None, dataset="Invented dataset", body=b"7"):
    entry = replace(
        _entry(),
        key=key,
        source_id=source or key,
        title_en=dataset,
        publisher="Invented publisher",
    )
    public = replace(
        anchor(entry.source_id, entry.key),
        dataset=dataset,
        payload=body,
        sha256=sha256(body),
    )
    fields = {
        name: getattr(public, name)
        for name in (
            "source_id",
            "file_key",
            "publisher",
            "dataset",
            "url",
            "licence",
            "retrieved_on",
            "sha256",
        )
    }
    return entry, replace(public, receipt=canonical(fields))


def checked(declared=None, *, years=(), anchors=None):
    declared = row() if declared is None else declared
    entry = {
        **ENTRY,
        "computed_by": declared.computed_by,
        "computed_version": declared.version,
        "source_keys": list(declared.source_keys),
        "source_ids": list(declared.source_ids),
        "unit": declared.unit,
    }
    if declared.needs_complete_years:
        entry["complete_years"] = list(years)
    return validate_manifest(
        yaml.safe_dump({declared.key: entry}).encode(),
        tuple(map(anchor, declared.source_keys)) if anchors is None else anchors,
        (declared,),
    )


def execute(value=Fraction(5, 2), *, shape=False, unit="people", reviewed=None):
    declared = replace(row(shape=shape), function=lambda *args: value, unit=unit)
    return run_computed(
        checked(declared),
        (pair(), pair("invented_second")),
        {} if reviewed is None else {declared.computed_by: reviewed},
        (declared,),
    )[0]


def test_empty_and_one_exact_result():
    assert run_computed(Manifest("a" * 64, ()), (), {}) == ()
    result = execute()
    assert result.value == Fraction(5, 2)
    assert result.record.key == "test.computed"
    assert result.record.computed_by == "invented_method"
    assert result.record.computed_version == "v1"
    assert result.record.unit == "people"
    assert result.record.reviewed_list_sha256 == "absent"
    assert result.record.sources == (pair()[1], pair("invented_second")[1])
    with pytest.raises(FrozenInstanceError):
        result.value = 4
    with pytest.raises(FrozenInstanceError):
        result.record.unit = "hours"


def test_files_in_row_order_and_three_positional_arguments():
    calls = []

    def method(*args):
        calls.append(args)
        return 3

    declared = replace(row(years=True), function=method)
    files = (pair("invented_second"), pair())
    run_computed(
        checked(declared, years=(2034, 2033)),
        files,
        {declared.computed_by: b"invented reviewed list"},
        (declared,),
    )
    assert calls == [((files[1], files[0]), (2034, 2033), b"invented reviewed list")]
    calls.clear()
    run_computed(checked(declared, years=(2034,)), files, {}, (declared,))
    assert calls == [((files[1], files[0]), (2034,), None)]


def test_entries_are_run_in_key_order():
    calls = []
    first = replace(
        row(),
        key="test.alpha",
        computed_by="alpha",
        function=lambda *a: calls.append("alpha") or 1,
    )
    last = replace(
        row(),
        key="test.zulu",
        computed_by="zulu",
        function=lambda *a: calls.append("zulu") or 2,
    )
    manifest = Manifest(
        "a" * 64,
        (),
        (checked(last).computed_entries[0], checked(first).computed_entries[0]),
    )
    result = run_computed(
        manifest, (pair(), pair("invented_second")), {}, (last, first)
    )
    assert calls == ["alpha", "zulu"]
    assert tuple(r.record.key for r in result) == ("test.alpha", "test.zulu")


def test_all_files_checked_before_any_call():
    calls = []
    first = replace(
        row(),
        source_keys=("invented_first",),
        function=lambda *a: calls.append("first") or 1,
    )
    last = replace(
        row(), key="test.zulu", computed_by="zulu", source_keys=("invented_second",)
    )
    manifest = Manifest(
        "a" * 64,
        (),
        (checked(first).computed_entries[0], checked(last).computed_entries[0]),
    )
    bad = pair("invented_second")
    bad = (bad[0], replace(bad[1], receipt=b"{}"))
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
        run_computed(manifest, (pair(), bad), {}, (first, last))
    assert calls == []


@pytest.mark.parametrize("field", ["source_id", "publisher", "dataset"])
def test_entry_anchor_binding(field):
    entry, public = pair()
    public = replace(public, **{field: "Other invented text"})
    fields = {
        name: getattr(public, name)
        for name in (
            "source_id",
            "file_key",
            "publisher",
            "dataset",
            "url",
            "licence",
            "retrieved_on",
            "sha256",
        )
    }
    public = replace(public, receipt=canonical(fields))
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
        run_computed(
            checked(declared),
            ((entry, public), pair("invented_second")),
            {},
            (declared,),
        )


def test_foreign_dataset_of_same_source():
    declared = replace(row(), function=lambda *a: 1)
    wrong = pair(
        "invented_first/foreign",
        source="invented_first",
        dataset="Invented other dataset",
    )
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FOREIGN_FILE$"):
        run_computed(
            checked(declared), (wrong, pair("invented_second")), {}, (declared,)
        )


def test_multiple_datasets_of_one_source_are_distinct():
    keys = ("shared/first", "shared/second")
    declared = replace(
        row(), function=lambda *a: 1, source_keys=("shared",), file_keys=keys
    )
    files = (
        pair(keys[0], source="shared"),
        pair(keys[1], source="shared", dataset="Invented second dataset"),
    )
    assert run_computed(checked(declared), files, {}, (declared,))[0].value == 1
    swapped = ((files[0][0], files[1][1]), (files[1][0], files[0][1]))
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
        run_computed(checked(declared), swapped, {}, (declared,))


def test_doubled_file():
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DUPLICATE_FILE$"):
        run_computed(
            checked(declared),
            (pair(), pair(), pair("invented_second")),
            {},
            (declared,),
        )


def test_missing_file():
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_MISSING_FILE$"):
        run_computed(checked(declared), (pair(),), {}, (declared,))


@pytest.mark.parametrize("files", [None, [], (None,), ((None, None),), ((None,),)])
def test_malformed_files(files):
    declared = row()
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
        run_computed(checked(declared), files, {}, (declared,))


@pytest.mark.parametrize("table", [(), (replace(row(), version="v2"),), (row(), row())])
def test_missing_changed_or_duplicate_declaration(table):
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(checked(), (pair(), pair("invented_second")), {}, table)


@pytest.mark.parametrize(
    "reviewed", [None, [], {"invented_method": None}, {"foreign": b"x"}]
)
def test_reviewed_list_refusals(reviewed):
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_REVIEWED$"):
        run_computed(checked(), (pair(), pair("invented_second")), reviewed, (row(),))


@pytest.mark.parametrize(
    "value",
    [
        2.5,
        True,
        False,
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        "2",
        None,
        [],
        (1, 2),
    ],
)
def test_number_kind(value):
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_NUMBER$"):
        execute(value)


@pytest.mark.parametrize(
    "value",
    [
        (),
        (("first", 1),),
        (("second", 2), ("first", 1)),
        (("first", 1), ("first", 2)),
        (("first", 1), ("second", 2), ("third", 3)),
        [("first", 1), ("second", 2)],
        (("first", 1, 2), ("second", 2)),
        (("foreign", 1), ("second", 2)),
    ],
)
def test_closed_index(value):
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_SHAPE$"):
        execute(value, shape=True)


def test_shape_numbers_and_immutable_result():
    value = (("first", Decimal("2.5")), ("second", Fraction(3, 2)))
    assert execute(value, shape=True).value == value
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_NUMBER$"):
        execute((("first", 1.0), ("second", 2)), shape=True)


def test_equal_numbers_in_two_forms():
    assert (
        execute(Decimal("2.50")).record.result_sha256
        == execute(Fraction(5, 2)).record.result_sha256
    )
    assert (
        execute(2).record.result_sha256 == execute(Decimal("2.00")).record.result_sha256
    )
    assert execute(2).record.result_sha256 != execute(3).record.result_sha256


def test_units_and_index_are_in_digest():
    assert (
        execute(2, unit="people").record.result_sha256
        != execute(2, unit="hours").record.result_sha256
    )
    shape = (("first", 1), ("second", 2))
    result = execute(shape, shape=True)
    declared = replace(
        row(shape=True),
        function=lambda *a: shape,
        result=("other_index", ("first", "second")),
    )
    other = run_computed(
        checked(declared), (pair(), pair("invented_second")), {}, (declared,)
    )[0]
    assert result.record.result_sha256 != other.record.result_sha256
    expected = {
        "unit": "people",
        "index": "invented_index",
        "members": [["first", ["1", "1"]], ["second", ["2", "1"]]],
    }
    assert result.record.result_sha256 == sha256(canonical(expected))


@given(st.integers(-(10**50), 10**50), st.integers(0, 15))
def test_exact_decimal_fraction_digest_property(coefficient, scale):
    decimal = Decimal((coefficient < 0, tuple(map(int, str(abs(coefficient)))), -scale))
    assert (
        execute(decimal).record.result_sha256
        == execute(Fraction(coefficient, 10**scale)).record.result_sha256
    )


def test_function_refusal_is_closed_and_has_no_chain():
    def method(*args):
        raise ValueError("invented-secret-sentinel 123.456")

    declared = replace(row(), function=method)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FUNCTION$") as caught:
        run_computed(
            checked(declared), (pair(), pair("invented_second")), {}, (declared,)
        )
    assert caught.value.args == ("COMPUTED_FUNCTION",)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert "sentinel" not in repr(caught.value)


def test_repr_hides_value_and_record():
    result = execute(Decimal("9876.54321"))
    assert repr(result) == "ComputedResult()"
    assert repr(result.record) == "ComputedEntryRecord()"


def test_invented_export_manifest_runner_and_input_record():
    def method(files, complete_years, reviewed):
        # Invented annual guests 4 + 6 = 10; guest nights 9 + 16 = 25.
        # 25 guest nights / 10 guests = 5/2 nights per guest.
        first, second = (json.loads(public.payload) for _, public in files)
        return Fraction(
            first["nights"] + second["nights"], first["guests"] + second["guests"]
        )

    declared = replace(row(), function=method, unit="nights per guest")
    files = (
        pair(body=b'{"guests":4,"nights":9}'),
        pair("invented_second", body=b'{"guests":6,"nights":16}'),
    )
    reviewed = b"invented reviewed list"
    result = run_computed(
        checked(declared), files, {declared.computed_by: reviewed}, (declared,)
    )[0]
    assert result.value == Fraction(5, 2)
    assert result.record.reviewed_list_sha256 == sha256(reviewed)
    record = build_identity(
        command=("build-world",),
        public_files=(
            *((f"/public/{entry.key}", public.sha256) for entry, public in files),
            ("/public/list", sha256(reviewed)),
        ),
        computed_entries=(result.record,),
        calibration_manifest="absent",
        scenario="absent",
        scenario_places="absent",
        code_commit="a" * 40,
        seed="invented-seed",
        calibration_set=tuple((name, "absent") for name in sorted(CALIBRATION_ROLES)),
        groups="absent",
        group_list="absent",
        scale=Fraction(1),
        roots=frozenset({"public"}),
    )
    encoded = json.loads(to_bytes(record))["computed_entries"][0]
    assert encoded["result_sha256"] == result.record.result_sha256
    assert encoded["sources"][0]["publisher"] == files[0][1].publisher
    assert "value" not in encoded


def test_closed_error_vocabulary():
    assert str(ComputedRunError("foreign sentinel")) == "COMPUTED_DECLARATION"


def test_list_containers_are_refused_even_when_contents_are_valid():
    declared = replace(row(), function=lambda *a: 1)
    valid = (pair(), pair("invented_second"))
    for files in (list(valid), (list(valid[0]), valid[1])):
        with pytest.raises(ComputedRunError, match=r"^COMPUTED_FILE$"):
            run_computed(checked(declared), files, {}, (declared,))


def test_late_missing_file_prevents_first_call():
    calls = []
    first = replace(
        row(),
        source_keys=("invented_first",),
        function=lambda *a: calls.append("first") or 1,
    )
    last = replace(
        row(), key="test.zulu", computed_by="zulu", source_keys=("invented_second",)
    )
    manifest = Manifest(
        "a" * 64,
        (),
        (checked(first).computed_entries[0], checked(last).computed_entries[0]),
    )
    try:
        with pytest.raises(ComputedRunError, match=r"^COMPUTED_MISSING_FILE$"):
            run_computed(manifest, (pair(),), {}, (first, last))
    finally:
        assert calls == []


def test_shape_unit_and_member_names_are_digest_inputs():
    shape = (("first", 1), ("second", 2))
    base = execute(shape, shape=True)
    assert (
        base.record.result_sha256
        != execute(shape, shape=True, unit="hours").record.result_sha256
    )
    renamed = (("one", 1), ("two", 2))
    declared = replace(
        row(shape=True),
        function=lambda *a: renamed,
        result=("invented_index", ("one", "two")),
    )
    other = run_computed(
        checked(declared), (pair(), pair("invented_second")), {}, (declared,)
    )[0]
    assert base.record.result_sha256 != other.record.result_sha256


def test_duplicate_closed_declaration():
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(
            checked(declared),
            (pair(), pair("invented_second")),
            {},
            (declared, declared),
        )


def test_changed_closed_declaration():
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(
            checked(declared),
            (pair(), pair("invented_second")),
            {},
            (replace(declared, version="v2"),),
        )


def test_extra_foreign_dataset():
    declared = replace(row(), function=lambda *a: 1)
    files = (
        pair(),
        pair("invented_second"),
        pair("invented_first/foreign", source="invented_first"),
    )
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FOREIGN_FILE$"):
        run_computed(checked(declared), files, {}, (declared,))


def test_foreign_reviewed_list():
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_REVIEWED$"):
        run_computed(
            checked(declared),
            (pair(), pair("invented_second")),
            {"foreign": b"invented list"},
            (declared,),
        )


def test_large_exact_integer_is_not_limited_by_int_string_conversion():
    value = 10**5000
    result = execute(value)
    assert result.record.result_sha256 == sha256(
        canonical({"unit": "people", "number": ["1" + "0" * 5000, "1"]})
    )
    assert result.record.result_sha256 == execute(Decimal(value)).record.result_sha256


@pytest.mark.parametrize(
    "change",
    [
        {"key": "invented.other"},
        {"computed_by": "other"},
        {"source_keys": ("invented_second", "invented_first")},
        {"source_ids": ("other",)},
        {"unit": "hours"},
        {"needs_complete_years": True},
    ],
)
def test_each_changed_field_of_the_closed_table_refuses(change):
    declared = replace(row(), function=lambda *a: 1)
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_DECLARATION$"):
        run_computed(
            checked(declared),
            (pair(), pair("invented_second")),
            {},
            (replace(declared, **change),),
        )


def test_the_digest_keeps_the_order_of_the_closed_index():
    turned = (("second", 2), ("first", 1))
    declared = replace(
        row(shape=True),
        function=lambda *a: turned,
        result=("invented_index", ("second", "first")),
    )
    result = run_computed(
        checked(declared), (pair(), pair("invented_second")), {}, (declared,)
    )[0]
    expected = {
        "unit": "people",
        "index": "invented_index",
        "members": [["second", ["2", "1"]], ["first", ["1", "1"]]],
    }
    assert result.record.result_sha256 == sha256(canonical(expected))
