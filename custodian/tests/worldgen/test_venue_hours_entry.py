"""Disabled venue-hour declaration: invented relative indices, never people."""

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_computed_file_keys import sealed
from custodian.tests.worldgen.test_sealed_world_manifest import anchor
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.mobility.cell_weights import GROUPS
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import computed, public_entries, venue_hours
from eii_custodian.worldgen.calibration.computed import CountedShapes
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.computed_run import run_computed

ROOT = repository_root(Path(__file__))
KEY = "mob.hourly_shape_by_category"
DAYS = ("weekday", "friday", "saturday")
HOURS = tuple(str(hour) for hour in range(24))
MEMBERS = tuple(f"{group}.{day}" for group in GROUPS for day in DAYS)
UNIT = "share of one hour in the day's relative busyness, never a number of people"
HEADER = "place_id,category_group,reviewer_role,reviewed_on\n"
LINKS = (("SYN-a", "cafe"), ("SYN-b", "cafe"), ("SYN-c", "park"))
ENTRIES = load_registry()


def reviewed(links=LINKS):
    return (
        HEADER
        + "".join(f"{venue},{group},invented,2031-01-01\n" for venue, group in links)
    ).encode()


def table():
    # All three day types: A=(1,3,0,...), sum 4, shares (1/4,3/4,0,...).
    # B=(2,1,0,...), sum 3, shares (2/3,1/3,0,...).
    # Their equal-venue mean is (11/24,13/24,0,...), count 2.
    # C=(3,1,0,...), sum 4, is alone: count 1 and no_shape, never its shape.
    return [
        {
            "place_id": venue,
            "day_of_week": day,
            "hour": hour,
            "busyness_index": bins[hour] if hour < 2 else 0,
            "retrieved_on": "2031-01-01",
            "provider_updated_on": None,
            "source_id": "busy_besttime",
        }
        for venue, bins in (("SYN-a", (1, 3)), ("SYN-b", (2, 1)), ("SYN-c", (3, 1)))
        for day in ("sunday", "friday", "saturday")
        for hour in range(24)
    ]


def files_for(rows=None, *, body=None, source="busy_besttime"):
    entry = next(row for row in ENTRIES if row.source_id == source)
    entry = replace(entry, key=source)
    payload = (
        body
        if body is not None
        else b"\n".join(
            json.dumps(row).encode() for row in (table() if rows is None else rows)
        )
    )
    held = sealed(
        anchor(source, source),
        publisher=entry.publisher,
        dataset=entry.title_en,
        payload=payload,
        sha256=sha256_hex(payload),
    )
    return ((entry, held),)


def manifest_bytes(
    key=KEY, method="pool_venue_shapes", source="busy_besttime", mark="S41", unit=UNIT
):
    return yaml.safe_dump(
        {
            key: {
                "status": "ANCHORED",
                "computed_by": method,
                "computed_version": "v1",
                "source_keys": [source],
                "source_ids": [mark],
                "unit": unit,
                "rule": "Compute invented public-shaped inputs only.",
            }
        }
    ).encode()


def run(rows=None, review=None):
    files = files_for(rows)
    checked = validate_manifest(
        manifest_bytes(), (files[0][1],), public_entries.PUBLIC_ENTRIES
    )
    return run_computed(
        checked,
        files,
        {"pool_venue_shapes": reviewed() if review is None else review},
        public_entries.PUBLIC_ENTRIES,
    )[0]


def compute(rows=None, review=None):
    return venue_hours.hourly_shape_by_category(
        files_for(rows), (), reviewed() if review is None else review
    )


def refuses(word, *, rows=None, body=None, review=None, files=None, years=()):
    with pytest.raises(Exception) as caught:
        venue_hours.hourly_shape_by_category(
            files_for(rows, body=body) if files is None else files,
            years,
            reviewed() if review is None else review,
        )
    assert type(caught.value) is ValueError
    assert str(caught.value) == word
    assert caught.value.args == (word,)
    assert repr(caught.value) == f"ValueError('{word}')"
    assert caught.value.__cause__ is caught.value.__context__ is None
    return caught.value


def test_two_venues_by_hand():
    result = run()
    found = {member: (count, shape) for member, count, shape in result.value}
    expected = tuple(
        zip(
            HOURS,
            (Fraction(11, 24), Fraction(13, 24), *([Fraction(0)] * 22)),
            strict=True,
        )
    )
    for day in DAYS:
        assert found[f"cafe.{day}"] == (2, expected)
        assert sum(value for _, value in found[f"cafe.{day}"][1]) == 1
    assert result.record.sources == (files_for()[0][1],)
    assert result.record.reviewed_list_sha256 == sha256_hex(reviewed())


def test_single_venue_and_no_flat_fallback():
    result = run()
    for day in DAYS:
        assert next(item for item in result.value if item[0] == f"park.{day}") == (
            f"park.{day}",
            1,
            "no_shape",
        )


def test_exact_fractions():
    for member, count, shape in compute():
        if count >= 2:
            assert all(type(value) is Fraction for _, value in shape), member


def test_closed_members_and_manifest_groups():
    settings = yaml.safe_load(
        (ROOT / "custodian/worldgen/calibration_manifest.yaml").read_bytes()
    )
    assert GROUPS == tuple(
        sorted(
            key.removeprefix("mob.category_attraction.")
            for key in settings
            if key.startswith("mob.category_attraction.")
        )
    )
    assert len(GROUPS) == 10
    assert tuple(member for member, _, _ in compute()) == MEMBERS
    assert next(item for item in compute() if item[0] == "other.weekday") == (
        "other.weekday",
        0,
        "no_shape",
    )
    row = next(row for row in public_entries.PUBLIC_ENTRIES if row.key == KEY)
    assert row.result == CountedShapes(
        "category_day", MEMBERS, "hour", HOURS, "venues", 2
    )


def test_orders_change_neither_result_nor_result_digest():
    first, second = run(), run(table()[::-1], reviewed(LINKS[::-1]))
    assert first.value == second.value
    assert first.record.result_sha256 == second.record.result_sha256


@given(
    st.lists(st.integers(min_value=0, max_value=100), min_size=24, max_size=24),
    st.integers(min_value=0, max_value=4),
)
@example([0] * 24, 1)
@example([1] * 24, 0)
@example([1] * 24, 2)
@example([1] * 24, 3)
@example([1] * 24, 4)
def test_whole_number_oracle(bins, case):
    rows = table()
    for row in rows:
        if row["place_id"] == "SYN-a":
            row["busyness_index"] = bins[row["hour"]]
    if case == 0:  # incomplete day
        rows = [
            row
            for row in rows
            if not (
                row["place_id"] == "SYN-a"
                and row["day_of_week"] == "sunday"
                and row["hour"] == 23
            )
        ]
    elif case == 1:  # zero-sum day
        rows = [
            {**row, "busyness_index": 0} if row["place_id"] == "SYN-a" else row
            for row in rows
        ]
    elif case == 2:  # linked venue with no row
        rows = [row for row in rows if row["place_id"] != "SYN-a"]
    elif case == 3:  # several weekdays, with a different denominator
        rows += [
            {**row, "day_of_week": "monday", "busyness_index": 1}
            for row in rows
            if row["place_id"] == "SYN-a" and row["day_of_week"] == "sunday"
        ]
    # Independent rational oracle: integer numerator/denominator operations only,
    # no hourly.py call, no Fraction until the final expected representation.
    expected = []
    for group in GROUPS:
        for day_type in DAYS:
            venues = []
            for venue, linked_group in LINKS:
                if linked_group != group:
                    continue
                days = []
                for day in ("sunday", "monday", "friday", "saturday"):
                    if ("weekday" if day in ("sunday", "monday") else day) != day_type:
                        continue
                    values = {
                        row["hour"]: row["busyness_index"]
                        for row in rows
                        if row["place_id"] == venue and row["day_of_week"] == day
                    }
                    total = sum(values.values())
                    if len(values) == 24 and total:
                        days.append((tuple(values[hour] for hour in range(24)), total))
                if days:
                    denominator = 1
                    for _, total in days:
                        denominator *= total
                    venues.append(
                        (
                            tuple(
                                sum(
                                    values[hour] * (denominator // total)
                                    for values, total in days
                                )
                                for hour in range(24)
                            ),
                            denominator * len(days),
                        )
                    )
            count = len(venues)
            shape = "no_shape"
            if count >= 2:
                denominator = 1
                for _, total in venues:
                    denominator *= total
                shape = tuple(
                    (
                        str(hour),
                        Fraction(
                            sum(
                                values[hour] * (denominator // total)
                                for values, total in venues
                            ),
                            denominator * count,
                        ),
                    )
                    for hour in range(24)
                )
            expected.append((f"{group}.{day_type}", count, shape))
    assert compute(rows) == tuple(expected)


@pytest.mark.parametrize(
    "files", [(), [], (None,), ((None, None),), ((None, None, None),)]
)
def test_file_form(files):
    refuses("public_files", files=files)


def test_two_files():
    refuses("public_files", files=files_for() * 2)


@pytest.mark.parametrize("years", [(2031,), [], None])
def test_no_years(years):
    refuses("public_years", years=years)


def test_missing_list():
    with pytest.raises(ValueError, match=r"^public_reviewed_missing$"):
        venue_hours.hourly_shape_by_category(files_for(), (), None)


@pytest.mark.parametrize(
    "review",
    [
        b"",
        b"not csv",
        b"\xff",
        HEADER.encode() + b"SYN-a,cafe,invented,no-date\n",
        (HEADER + "SYN-a,cafe,invented,2031-01-01\n" * 2).encode(),
        "text",
    ],
)
def test_unreadable_list(review):
    refuses("public_reviewed", review=review)


def test_non_bytes_review_is_not_admitted_even_when_decodable():
    refuses("public_reviewed", review=bytearray(reviewed()))


def test_unknown_group():
    refuses("public_group", review=reviewed((("SYN-a", "SYN-unknown"), *LINKS[1:])))


def test_repository_list_is_not_a_mapping_to_the_ten_groups():
    refuses(
        "public_group",
        review=(
            ROOT / "custodian/publicdata/review/busy_besttime_venues.csv"
        ).read_bytes(),
    )


@pytest.mark.parametrize("body", [b"null", b"[]", b"1", b'"text"'])
def test_row_is_an_object(body):
    refuses("public_row_object", body=body)


def test_missing_field():
    rows = table()
    del rows[0]["hour"]
    refuses("public_row_missing", rows=rows)


def test_additional_field():
    rows = table()
    rows[0]["SYN-extra"] = "SYN-marker"
    refuses("public_row_extra", rows=rows)


@pytest.mark.parametrize(
    "body", [b'{"hour":0,"hour":1}', b"not json", b'{"hour":NaN}', b"\xff", b"[" * 2000]
)
def test_doubled_field_and_malformed_json(body):
    refuses("public_row_json", body=body)


def test_wrong_source():
    rows = table()
    rows[0]["source_id"] = "SYN-another-source"
    refuses("public_source", rows=rows)
    entry, held = files_for()[0]
    refuses("public_source", files=((replace(entry, source_id="SYN-wrong"), held),))
    refuses(
        "public_source", files=((replace(entry, key="busy_besttime/SYN-other"), held),)
    )


def test_unlisted_venue():
    rows = table()
    rows[0]["place_id"] = "SYN-unlisted"
    refuses("public_venue", rows=rows)


def test_doubled_row():
    refuses("public_duplicate", rows=[*table(), table()[0]])


@pytest.mark.parametrize(
    "change",
    [
        {"hour": True},
        {"hour": 24},
        {"busyness_index": -1},
        {"busyness_index": 101},
        {"day_of_week": "SYN-day"},
        {"provider_updated_on": []},
    ],
)
def test_invalid_row_values(change):
    rows = table()
    index = 1 if change.get("hour") is True else 0
    rows[index] = {**rows[index], **change}
    refuses("public_computation", rows=rows)


def test_markers_never_leave_refusals(monkeypatch):
    marker = "SYN-venue-marker SYN-group-marker 9876543210987"

    def inner(*args, **kwargs):
        raise ValueError(marker)

    with monkeypatch.context() as patched:
        patched.setattr(venue_hours, "pool_venue_shapes", inner)
        error = refuses("public_computation")
        assert marker not in str(error) + repr(error)
        assert error.__cause__ is error.__context__ is None

    rows = table()
    rows[0]["place_id"] = "SYN-venue-marker"
    refuses("public_venue", rows=rows)
    refuses(
        "public_group",
        review=reviewed((("SYN-a", "SYN-group-marker"), *LINKS[1:])),
    )
    rows = table()
    rows[0]["busyness_index"] = 9876543210987
    refuses("public_computation", rows=rows)


def test_empty_rows_and_header_only_list_have_closed_zero_counts():
    assert compute([], HEADER.encode()) == tuple(
        (member, 0, "no_shape") for member in MEMBERS
    )


def test_inner_review_refusal_is_value_free(monkeypatch):
    def inner(*args):
        raise ValueError("SYN-venue-marker SYN-group-marker 9876543210987")

    monkeypatch.setattr(venue_hours, "load_venues", inner)
    refuses("public_reviewed")


def test_row_metadata_manifest_and_off():
    row = next(row for row in public_entries.PUBLIC_ENTRIES if row.key == KEY)
    files = files_for()
    assert (
        validate_manifest(
            manifest_bytes(), (files[0][1],), public_entries.PUBLIC_ENTRIES
        )
        .computed_entries[0]
        .key
        == KEY
    )
    assert row.function is venue_hours.hourly_shape_by_category
    assert row.source_keys == ("busy_besttime",)
    assert row.source_ids == ("S41",)
    assert row.version == "v1" and row.needs_complete_years is False
    assert row.unit == UNIT
    assert computed.COMPUTED == ()
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(manifest_bytes(), (files[0][1],))
