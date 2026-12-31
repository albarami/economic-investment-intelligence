"""Decision 0137. Only a cell may follow an invented address through the swap."""

import csv
import io
import json
from dataclasses import replace
from itertools import permutations
from pathlib import Path
from random import Random
from unittest.mock import patch

import pytest
from builders import person, write_catalogue
from employment_swap_fixture import assert_same_bytes, read_rows, run_bytes
from hypothesis import given
from hypothesis import strategies as st
from residence_swap_fixture import AS_OF, SEED, base_request, raw_row

import h3
from eii_custodian.conformance.constants import RESIDENCE_DENY_COLUMNS
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.publicdata.frame.grid import point_cell
from eii_custodian.worldgen.adapters import residence_swap
from eii_custodian.worldgen.adapters.residence_swap import (
    FORBIDDEN_ADDRESS_SENTINEL,
    RawAddressResidence,
    SwapRefusal,
    SwapRequest,
    inject_residence_swap,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import address
from eii_custodian.worldgen.residence.address import AddressMap, AddressRow, RawHome

from .test_homes_address import CELLS, OTHER_VERSION, SOURCE, VERSION, _digest, _handed
from .test_pay_register_keys import _said
from .test_residence_address_bytes import ADDRESSES, _needles
from .test_swap_no_trace import MANIFEST, _paths, _tree, observed_feed

# Two fine cells and a coarse one in the invented frame. No source address file.
FIRST = AddressRow("INVZ-QUARTZ", "INVS-PLUMED", "INVB-VELVET", CELLS[0])
MIDDLE = AddressRow("INVZ-COBALT", "INVS-ORCHID", "INVB-ZEPHYR", CELLS[1])
LAST = AddressRow("INVZ-TOPAZZ", "INVS-MARBLE", "INVB-WILLOW", CELLS[-1])
TABLE = (FIRST, MIDDLE, LAST)
MAP = AddressMap(VERSION, _digest(VERSION, TABLE), TABLE)
TWIN = replace(LAST, cell=FIRST.cell)
AMBIGUOUS = _handed(MAP, (*TABLE, TWIN))
PARTS = ("zone", "street", "building")
ORDERS = tuple(permutations(range(len(TABLE))))


def _row(index: int, home: AddressRow | RawHome = FIRST) -> RawAddressResidence:
    return RawAddressResidence(
        person(index), home.zone, home.street, home.building, "family", AS_OF
    )


def _request(folder: Path, rows=None, table=MAP) -> SwapRequest:
    request = base_request(folder)
    write_catalogue(
        request.cell_catalogue,
        tuple(
            (str(cell), str(h3.get_resolution(h3.int_to_str(cell))), "true")
            for cell in CELLS
        ),
    )
    return replace(
        request,
        raw_rows=(_row(1),) if rows is None else rows,
        address_map=table,
    )


def _population(folder: Path) -> SwapRequest:
    """Six unplaced out of 201 stay above DAT-54. Seven fall below it."""
    unplaced = (
        replace(_row(1), zone="INVZ-ABSENT"),
        replace(_row(2), street="INVS-ABSENT"),
        replace(_row(3), building="INVB-ABSENT"),
        replace(_row(4), street=FIRST.zone, zone=FIRST.street),
        replace(_row(5), building=""),
        _row(6, LAST),
    )
    rows = (*unplaced, *(_row(index) for index in range(7, 202)))
    return replace(_request(folder, rows, AMBIGUOUS), volume_envelope=201)


def _refused(request: SwapRequest, reason: str, rules=()) -> SwapRefusal:
    folder = request.output_dir.parent
    before = _tree(folder)
    with pytest.raises(SwapRefusal) as caught:
        inject_residence_swap(request)
    assert _tree(folder) == before
    error = caught.value
    assert error.reason == reason
    assert error.args == (reason,)
    assert error.rule_ids == rules
    return error


def test_t1_hand_written_through_linkage(tmp_path: Path) -> None:
    rows = (
        RawAddressResidence(
            person(2), LAST.zone, LAST.street, LAST.building, "institution", AS_OF
        ),
        RawAddressResidence(
            person(1), FIRST.zone, FIRST.street, FIRST.building, "labour", AS_OF
        ),
    )
    result = inject_residence_swap(_request(tmp_path, rows))
    assert result.feed_verdict == "pass"
    assert result.linked_resident_months == 1
    assert read_rows(result.bundle / "residence.csv") == [
        {
            **CONTRACT_MARKERS["residence.v1"],
            "as_of_date": AS_OF,
            "person_id": person(index),
            "residence_cell": str(cell),
            "cell_status": "resolved",
            "housing_class": housing,
            "address_updated_on": "",
        }
        for index, cell, housing in (
            (1, FIRST.cell, "labour_accommodation"),
            (2, LAST.cell, "institution"),
        )
    ]
    (linked,) = read_rows(result.link_output / "linked_resident_month.csv")
    assert linked["residence_cell"] == str(FIRST.cell)
    assert linked["cell_status"] == "resolved"
    assert linked["housing_class"] == "labour_accommodation"


def test_t2_no_guess_or_lost_person(tmp_path: Path) -> None:
    request = _population(tmp_path)
    with (
        patch.object(address, "_copy_map", wraps=address._copy_map) as copied,
        patch.object(address, "_digest", wraps=address._digest) as hashed,
        patch.object(address, "_map_indexes", wraps=address._map_indexes) as indexed,
    ):
        result = inject_residence_swap(request)
    assert (copied.call_count, hashed.call_count, indexed.call_count) == (1, 1, 1)
    rows = read_rows(result.bundle / "residence.csv")
    assert [row["person_id"] for row in rows] == [person(i) for i in range(1, 202)]
    for i, row in enumerate(rows, start=1):
        expected = ("", "unresolved") if i <= 6 else (str(FIRST.cell), "resolved")
        assert (row["residence_cell"], row["cell_status"]) == expected
        assert row["housing_class"] == "family_housing"
    (linked,) = read_rows(result.link_output / "linked_resident_month.csv")
    assert (linked["residence_cell"], linked["cell_status"]) == ("", "unresolved")
    receipt = json.loads(result.adapter_manifest.read_bytes())["address_receipt"]
    assert (receipt["unresolved"], receipt["ambiguous"]) == (5, 1)


def test_t3_one_more_unplaced_refused_by_feed(tmp_path: Path) -> None:
    request = _population(tmp_path)
    rows = (*request.raw_rows[:-1], replace(request.raw_rows[-1], street=""))
    with observed_feed(residence_swap) as seen:
        _refused(replace(request, raw_rows=rows), "FEED_REFUSED", ("DAT-54",))
    assert seen.report.verdict == "refuse"
    assert seen.files["residence.csv"].count(b",unresolved,") == 7


@pytest.mark.parametrize(
    "table,reason",
    [
        (replace(MAP, sha256="0" * 64), "address_receipt_keys"),
        (_handed(replace(MAP, version="foreign"), TABLE), "address_receipt_keys"),
        (_handed(MAP, (*TABLE[:-1], replace(LAST, cell=None))), "address_input"),
        (_handed(MAP, (*TABLE[:-1], replace(LAST, cell=42))), "address_input"),
        (object(), "address_input"),
    ],
    ids=["hash", "label", "missing-cell", "non-cell", "type"],
)
def test_t4_bad_table(tmp_path: Path, table, reason: str) -> None:
    _refused(_request(tmp_path, table=table), reason)


def test_t4_same_address_and_cell_twice_is_one_match(tmp_path: Path) -> None:
    table = _handed(MAP, (*TABLE, FIRST))
    result = inject_residence_swap(_request(tmp_path, table=table))
    (row,) = read_rows(result.bundle / "residence.csv")
    assert (row["residence_cell"], row["cell_status"]) == (str(FIRST.cell), "resolved")
    receipt = json.loads(result.adapter_manifest.read_bytes())["address_receipt"]
    assert receipt == address.address_receipt(SOURCE, table, ["matched"], 1)


def test_t5_border_repeats(tmp_path: Path) -> None:
    left = h3.int_to_str(FIRST.cell)
    right = next(
        cell
        for cell in sorted(h3.grid_disk(left, 1))
        if cell != left and h3.str_to_int(cell) in CELLS
    )
    pair = frozenset({FIRST.cell, h3.str_to_int(right)})
    ends = set(h3.cell_to_boundary(left)) & set(h3.cell_to_boundary(right))
    assert len(ends) == 2
    lat, lon = (sum(values) / 2 for values in zip(*ends, strict=True))
    expected = point_cell(lon, lat, pair)
    assert expected in pair
    outputs = []
    for run in ("first", "again"):
        table = address.build_address_map(((lon, lat),), pair, (), VERSION, SEED)
        request = _request(tmp_path / run, (_row(1, table.rows[0]),), table)
        result = inject_residence_swap(request)
        (row,) = read_rows(result.bundle / "residence.csv")
        assert row["residence_cell"] == str(expected)
        files = run_bytes(result)
        for coordinate in (lon, lat):
            assert all(str(coordinate).encode() not in data for data in files.values())
        outputs.append(files)
    assert_same_bytes(*outputs)


def _no_parts(rows, surfaces: dict[str, bytes]) -> None:
    needles = {
        piece
        for row in rows
        for field in PARTS
        for piece in _needles(getattr(row, field))
    }
    assert needles
    assert not [
        name for name, data in surfaces.items() if any(n in data for n in needles)
    ]


def test_t6_first_middle_last_bytes_and_refusal_chains(tmp_path: Path) -> None:
    rows = tuple(_row(i, item) for i, item in enumerate(TABLE, 1))
    request = _request(tmp_path / "accepted", rows)
    with patch.object(
        residence_swap, "_write_bundle", wraps=residence_swap._write_bundle
    ) as writer:
        result = inject_residence_swap(request)
    staged = writer.call_args.args[0]
    assert staged.raw_rows == () and staged.address_map is None
    files = run_bytes(result)
    assert set(files) == set(_paths("residence"))
    _no_parts(rows, files)
    for index, row in enumerate(rows):
        assert str(row) == repr(row) == "RawAddressResidence()"
        bad = replace(row, property_type="planted")
        changed = (*rows[:index], bad, *rows[index + 1 :])
        error = _refused(_request(tmp_path / str(index), changed), "PROPERTY_TYPE")
        _no_parts(rows, {"chain": (_said(error) + repr(vars(error))).encode()})

    # Inspect a late refusal while even the private feed is still visible.
    late = _request(tmp_path / "late", rows, AMBIGUOUS)
    with observed_feed(residence_swap) as seen:
        error = _refused(late, "FEED_REFUSED", ("DAT-54",))
    _no_parts(rows, {**seen.files, "chain": _said(error).encode()})


def test_t6_unplaced_text_and_coordinate_leave_no_trace(tmp_path: Path) -> None:
    request = _population(tmp_path)
    raw = replace(
        _row(1), zone=ADDRESSES[0], street=ADDRESSES[1], building="1.273645, 2.461237"
    )
    rows = (raw, *request.raw_rows[1:])
    result = inject_residence_swap(replace(request, raw_rows=rows))
    _no_parts((raw,), run_bytes(result))


@pytest.mark.parametrize(
    "field",
    [
        "seed",
        "generator_name",
        "generator_version",
        "fixture_name",
        "method",
        "method_version",
    ],
)
def test_t6_no_address_in_manifest_inputs(tmp_path: Path, field: str) -> None:
    request = _request(tmp_path)
    if field == "seed":
        request = replace(request, seed=FIRST.zone)
    elif field.startswith("generator_"):
        marker = replace(request.marker, **{field: FIRST.street})
        request = replace(request, marker=marker)
    else:
        lineage = replace(request.lineage, **{field: FIRST.building})
        request = replace(request, lineage=lineage)
    error = _refused(request, "address_in_output")
    _no_parts((FIRST,), {"chain": _said(error).encode()})


def test_t6_malformed_map_does_not_chain_text(tmp_path: Path) -> None:
    def interrupted():
        yield FIRST
        raise ValueError(FIRST.building)

    request = _request(tmp_path, table=replace(MAP, rows=interrupted()))
    error = _refused(request, "address_input")
    _no_parts((FIRST,), {"chain": (_said(error) + repr(vars(error))).encode()})


def _csv_copy(rows):
    text = io.StringIO()
    keys = ("person_id", *PARTS, "property_type", "as_of_date")
    writer = csv.writer(text, quoting=csv.QUOTE_ALL)
    writer.writerow(keys)
    writer.writerows([getattr(row, key) for key in keys] for row in rows)
    text.seek(0)
    return tuple(RawAddressResidence(**item) for item in csv.DictReader(text))


# Draw without replacement so every file order runs, including the identity.
@pytest.mark.parametrize("order", Random(SEED).sample(ORDERS, k=len(ORDERS)))
def test_t7_drawn_order_csv_and_generator(tmp_path: Path, order) -> None:
    people = tuple((person(i), row.cell) for i, row in enumerate(TABLE, 1))
    generated = address.homes_through_the_resolver(people, MAP, SEED)
    rows = tuple(
        _row(i, address.address_of(cell, MAP, ident, SEED))
        for i, (ident, cell) in enumerate(people, 1)
    )
    shuffled = tuple(rows[i] for i in order)
    request = _request(tmp_path / "hand", rows)
    with patch.object(address, "resolve_homes", wraps=address.resolve_homes) as spy:
        result = inject_residence_swap(request)
    assert spy.call_count == 1
    assert tuple(spy.call_args.args[0]) == tuple(
        RawHome(row.zone, row.street, row.building) for row in rows
    )
    written = read_rows(result.bundle / "residence.csv")
    assert [
        (row["person_id"], row["residence_cell"], row["cell_status"]) for row in written
    ] == [
        (ident, str(home.cell), home.status)
        for (ident, _), home in zip(people, generated, strict=True)
    ]
    for name, other in (("drawn", shuffled), ("csv", _csv_copy(shuffled))):
        again = inject_residence_swap(_request(tmp_path / name, other))
        assert_same_bytes(run_bytes(result), run_bytes(again))


@given(order=st.permutations(range(4)))
def test_t7_batch_matches_single_and_receipt(order) -> None:
    homes = (
        RawHome(FIRST.zone, FIRST.street, FIRST.building),
        RawHome(LAST.zone, LAST.street, LAST.building),
        RawHome(MIDDLE.zone, FIRST.street, FIRST.building),
        RawHome("", FIRST.street, FIRST.building),
    )
    drawn = tuple(homes[index] for index in order)
    results, receipt = address.resolve_homes(drawn, AMBIGUOUS)
    expected = tuple(address.resolve_home(home, AMBIGUOUS) for home in drawn)
    assert results == expected
    assert receipt == address.address_receipt(
        SOURCE, AMBIGUOUS, [item.outcome for item in expected], len(drawn)
    )


@pytest.mark.parametrize(
    "value",
    [None, FIRST, RawHome(FIRST.zone, None, FIRST.building)],
    ids=["empty", "wrong-record", "wrong-part"],
)
def test_t7_batch_refuses_bad_input(value) -> None:
    with pytest.raises(WorldRefusal, match=r"^address_input$"):
        address.resolve_homes((value,), MAP)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"person_id": "4" * 8}, "BARE_EIGHT_DIGIT"),
        ({"person_id": "5" * 11}, "BARE_ELEVEN_DIGIT"),
        ({"person_id": "LOOKALIKE RESIDENT"}, "REALISTIC_PERSON"),
        ({"as_of_date": "2026-02-28"}, "MONTH_COVERAGE"),
        ({"as_of_date": "2026-01-" + FIRST.building}, "MONTH_COVERAGE"),
        ({"property_type": "planted"}, "PROPERTY_TYPE"),
        ({"extra": (("other", "unused"),)}, "RAW_FIELD_REJECTED"),
        ({"extra": (("cell_status", "resolved"),)}, "RAW_FIELD_REJECTED"),
        ({"extra": (("gender", "unused"),)}, "GENDER_ATTRIBUTE"),
        ({"extra": (("sex", "unused"),)}, "GENDER_ATTRIBUTE"),
        ({"extra": (("nationality", "unused"),)}, "GENDER_ATTRIBUTE"),
        ({"extra": (("nationality_group", "unused"),)}, "GENDER_ATTRIBUTE"),
    ],
)
def test_t8_one_guard_at_a_time(tmp_path: Path, change, reason: str) -> None:
    request = _request(tmp_path, (replace(_row(1), **change),))
    _refused(request, reason)


@pytest.mark.parametrize("field", sorted(RESIDENCE_DENY_COLUMNS))
def test_t8_no_address_or_coordinate_column(tmp_path: Path, field: str) -> None:
    row = replace(_row(1), extra=((field, FIRST.street),))
    _refused(_request(tmp_path, (row,)), "DAT50_EMITTED")


@pytest.mark.parametrize("field", PARTS)
@pytest.mark.parametrize(
    "text,reason",
    [
        ("invented " + "٤" * 8 + " end", "ADDRESS_DIGIT_RUN"),
        ("invented " + "5" * 11 + " end", "ADDRESS_DIGIT_RUN"),
        (FORBIDDEN_ADDRESS_SENTINEL, "ADDRESS_SENTINEL"),
    ],
    ids=["eight", "eleven", "sentinel"],
)
def test_t8_screen_each_part(tmp_path: Path, field, text, reason) -> None:
    row = replace(_row(1), **{field: text})
    _refused(_request(tmp_path, (row,)), reason)


@pytest.mark.parametrize(
    "field", ["person_id", *PARTS, "property_type", "as_of_date", "extra"]
)
def test_t8_wrong_field_type(tmp_path: Path, field) -> None:
    row = replace(_row(1), **{field: None})
    _refused(_request(tmp_path, (row,)), "RAW_FIELD_REJECTED")


@pytest.mark.parametrize("extra", [[], (("unused",),), ((None, FIRST.zone),)])
def test_t8_malformed_extra(tmp_path: Path, extra) -> None:
    row = replace(_row(1), extra=extra)
    _refused(_request(tmp_path, (row,)), "RAW_FIELD_REJECTED")


def test_t8_extra_month_reaches_feed(tmp_path: Path) -> None:
    rows = (_row(1), replace(_row(1), as_of_date="2026-02-28"))
    _refused(_request(tmp_path, rows), "FEED_REFUSED", ("DAT-05", "DAT-10"))


def test_t8_require_fixed_rows(tmp_path: Path) -> None:
    # Two traversals of an arbitrary iterable could bind a cell to another person.
    _refused(_request(tmp_path, [_row(1)]), "RAW_FIELD_REJECTED")


def test_t8_duplicate_month(tmp_path: Path) -> None:
    _refused(_request(tmp_path, (_row(1), _row(1, MIDDLE))), "KEY_NOT_UNIQUE")


def test_t8_envelope_still_applies(tmp_path: Path) -> None:
    request = _request(tmp_path, (_row(1), _row(2)))
    _refused(replace(request, volume_envelope=1), "VOLUME_ENVELOPE")


def test_t8_unknown_housing_reaches_quality_check(tmp_path: Path) -> None:
    row = replace(_row(1), property_type="unknown")
    _refused(_request(tmp_path, (row,)), "FEED_REFUSED", ("DAT-54",))


@pytest.mark.parametrize("with_table", [True, False])
@pytest.mark.parametrize("old_first", [True, False])
def test_t8_cannot_mix(tmp_path: Path, with_table, old_first) -> None:
    rows = (raw_row(region=str(FIRST.cell)), _row(2))
    if not old_first:
        rows = rows[::-1]
    request = _request(tmp_path, rows, MAP if with_table else None)
    _refused(request, "RAW_FIELD_REJECTED")


def test_t8_missing_table(tmp_path: Path) -> None:
    _refused(_request(tmp_path, table=None), "RAW_FIELD_REJECTED")


def test_t8_extra_table(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    _refused(replace(request, address_map=MAP), "RAW_FIELD_REJECTED")


def test_t7_unplaced_shuffled_csv(tmp_path: Path) -> None:
    request = _population(tmp_path / "first")
    second = _population(tmp_path / "second")
    rows = _csv_copy(reversed(request.raw_rows))
    reordered = replace(AMBIGUOUS, rows=AMBIGUOUS.rows[::-1])
    other = replace(second, raw_rows=rows, address_map=reordered)
    assert_same_bytes(
        run_bytes(inject_residence_swap(request)),
        run_bytes(inject_residence_swap(other)),
    )


def test_t9_hand_count_and_receipt_only_in_adapter(tmp_path: Path) -> None:
    result = inject_residence_swap(_population(tmp_path))
    files = run_bytes(result)
    receipt = json.loads(files.pop(MANIFEST))["address_receipt"]
    assert receipt == {
        "source": SOURCE,
        "version": VERSION,
        "sha256": AMBIGUOUS.sha256,
        "matched": 195,
        "ambiguous": 1,
        "unresolved": 5,
    }
    counted = sum(receipt[key] for key in ("matched", "ambiguous", "unresolved"))
    assert counted == len(read_rows(result.bundle / "residence.csv")) == 201
    for value in ("address_receipt", SOURCE, VERSION, AMBIGUOUS.sha256):
        assert all(value.encode() not in payload for payload in files.values())


def test_t9_version_and_unused_row_bind_the_receipt(tmp_path: Path) -> None:
    changed = _handed(MAP, (FIRST, MIDDLE))
    versioned = _handed(replace(MAP, version=OTHER_VERSION), TABLE)
    outputs = []
    for i, table in enumerate((MAP, changed, versioned)):
        result = inject_residence_swap(_request(tmp_path / str(i), table=table))
        files = run_bytes(result)
        receipt = json.loads(files.pop(MANIFEST))["address_receipt"]
        assert receipt == address.address_receipt(SOURCE, table, ["matched"], 1)
        outputs.append(files)
    assert len({table.sha256 for table in (MAP, changed, versioned)}) == 3
    assert_same_bytes(outputs[0], outputs[1])
    assert_same_bytes(outputs[0], outputs[2])


@pytest.mark.parametrize(
    "real_input,reason",
    [(True, "address_receipt_keys"), (False, "address_input")],
    ids=["real-input", "stand-in"],
)
def test_address_step_preserves_world_refusal(tmp_path: Path, real_input, reason):
    table = replace(MAP, sha256="0" * 64) if real_input else MAP
    request = _request(tmp_path, table=table)
    original = address.resolve_homes
    first_refusals = []

    def resolve(homes, handed_map):
        try:
            if not real_input:
                raise WorldRefusal(reason)
            return original(homes, handed_map)
        except WorldRefusal as refusal:
            first_refusals.append(refusal)
            raise

    returned = None
    with patch.object(address, "resolve_homes", side_effect=resolve) as resolver:
        try:
            residence_swap._resolve_rows(request)
        except Exception as refusal:
            returned = refusal
    assert resolver.call_count == 1
    assert len(first_refusals) == 1
    assert first_refusals[0].args == (reason,)
    assert type(returned) is SwapRefusal
    assert returned.reason == reason
    assert returned.args == (reason,)
    assert returned.__cause__ is first_refusals[0]
