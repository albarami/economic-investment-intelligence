"""The reviewed reference table; only invented places enter the cell model."""

import csv
import hashlib
import io
from collections import Counter
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_mobility_cell_weights import pull
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.cell_weights import GROUPS, mapping_digest
from eii_custodian.mobility.models import CategoryWeight, MobilityRefusal
from eii_custodian.mobility.place_counts import PlaceRow
from eii_custodian.mobility.place_groups import grouped_venues, read_place_groups
from eii_custodian.publicdata.busyness.review import load_venues

REVIEW = Path("custodian/publicdata/review")
TABLE = (REVIEW / "place_category_groups.csv").read_bytes()
CATEGORIES = (REVIEW / "places_ovt_categories.csv").read_bytes()
VENUES = (REVIEW / "busy_besttime_venues.csv").read_bytes()
HEADER = "kind,name,place_group,basis,sorter_one,sorter_two,reason"
MARKER = "invented_PRIVATE_marker"


def rows(data=TABLE):
    return list(csv.DictReader(io.StringIO(data.decode(), newline="")))


def encode(items, header=HEADER):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=header.split(","), lineterminator="\n")
    writer.writeheader()
    writer.writerows(items)
    return stream.getvalue().encode()


def read(data=TABLE, categories=CATEGORIES, venues=VENUES):
    return read_place_groups(data, categories=categories, venues=venues)


def changed(index=0, **fields):
    items = rows()
    items[index].update(fields)
    return encode(items)


def refuse(data, reason, **kwargs):
    with pytest.raises(MobilityRefusal, match=f"^{reason}$") as caught:
        read(data, **kwargs)
    assert caught.value.reason == reason
    return caught.value


def test_real_inventory_and_twelve_dispositions():
    result = read()
    assert len(rows()) == 240
    assert len(result.categories.rows) == 215
    assert len(result.venue_groups) == 25
    assert result.venue_groups == tuple(sorted(result.venue_groups))
    assert Counter(r["basis"] for r in rows()) == {
        "both_sorters": 211,
        "one_common_group": 17,
        "advisor_disposition": 12,
    }
    # Decision 0345, "How the groups were found" and the reviewed table.
    assert {
        (r["kind"], r["name"]): r["place_group"]
        for r in rows()
        if r["basis"] == "advisor_disposition"
    } == {
        ("place_category", "arts_and_entertainment"): "entertainment",
        ("place_category", "campground"): "park",
        ("place_category", "food_and_drink"): "restaurant",
        ("place_category", "food_service"): "other",
        ("place_category", "market"): "mall",
        ("place_category", "pier"): "other",
        ("place_category", "place_of_worship"): "other",
        ("place_category", "science_attraction"): "culture",
        ("place_category", "winery"): "other",
        ("venue_group", "automotive"): "other",
        ("venue_group", "food_and_drink_other"): "restaurant",
        ("venue_group", "place_of_worship"): "other",
    }
    assert {r.group for r in result.categories.rows} == set(GROUPS)
    assert {g for _, g in result.venue_groups} == set(GROUPS) - {"mosque"}
    assert result.categories.sha256 == mapping_digest(result.categories.rows)
    assert result.table_sha256 == hashlib.sha256(TABLE).hexdigest()
    with pytest.raises(FrozenInstanceError):
        result.table_sha256 = "changed"


def test_into_cell_pull_and_unlisted_coverage(tmp_path):
    result = read()
    # The stage names a place without a category; the word stands in no table.
    assert "no_category" not in {r.category for r in result.categories.rows}
    actual = pull(
        tmp_path,
        mapping=result.categories,
        places=(
            PlaceRow("invented-a", "food_and_drink", 880501),
            PlaceRow("invented-b", "food_and_drink", 880501),
            PlaceRow("invented-c", "food_service", 880501),
            PlaceRow("invented-d", "no_category", 880501),
            PlaceRow("invented-e", "invented_new_category", 880501),
        ),
    )
    # One square: two meal places * 2.5 = 5; one service + two unlisted * 1.5 = 4.5.
    assert actual.attraction == (
        CategoryWeight(880501, "other", Decimal("4.5")),
        CategoryWeight(880501, "restaurant", Decimal("5.0")),
    )
    assert actual.places_unlisted == 2
    assert actual.places_without_group == 0
    assert actual.mapping_sha256 == mapping_digest(result.categories.rows)


def test_an_empty_category_stays_refused(tmp_path):
    with pytest.raises(MobilityRefusal) as caught:
        pull(
            tmp_path,
            mapping=read().categories,
            places=(PlaceRow("invented-a", "", 880501),),
        )
    assert str(caught.value) == "input_shape"


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("kind", "unknown", "unknown_enum"),
        ("place_group", MARKER, "unknown_enum"),
        ("basis", "unknown", "unknown_enum"),
        ("name", "", "cache_schema"),
        ("name", " ", "cache_schema"),
        ("sorter_one", MARKER, "unknown_enum"),
        ("sorter_one", "other;other", "cache_schema"),
        ("sorter_one", "other;park;cafe", "cache_schema"),
        ("sorter_one", ";other", "unknown_enum"),
        ("sorter_one", "othership", "unknown_enum"),
        ("sorter_one", "other;parklike", "unknown_enum"),
    ],
)
def test_row_refusals(field, value, reason):
    refuse(changed(**{field: value}), reason)


@pytest.mark.parametrize(
    ("basis", "fields"),
    [
        ("both_sorters", {"sorter_two": "park"}),
        ("both_sorters", {"place_group": "park"}),
        ("both_sorters", {"reason": "invented reason"}),
        ("one_common_group", {"basis": "one_common_group"}),
        ("one_common_group", {"sorter_two": "other;park", "reason": ""}),
        (
            "one_common_group",
            {"sorter_two": "other;park", "reason": "why", "place_group": "park"},
        ),
        ("advisor_disposition", {"basis": "advisor_disposition", "reason": "why"}),
        (
            "advisor_disposition",
            {
                "basis": "advisor_disposition",
                "sorter_two": "other;park",
                "reason": "why",
            },
        ),
    ],
)
def test_basis_refusals(basis, fields):
    refuse(changed(**{"basis": basis, **fields}), "cache_schema")


def test_advisor_requires_reason():
    index = next(i for i, r in enumerate(rows()) if r["basis"] == "advisor_disposition")
    refuse(changed(index, reason=""), "cache_schema")


@pytest.mark.parametrize("index", range(240))
@pytest.mark.parametrize("fault", ["missing", "doubled", "renamed"])
def test_generated_inventory(index, fault):
    items = rows()
    if fault == "missing":
        del items[index]
    elif fault == "doubled":
        items.insert(index, dict(items[index]))
    else:
        items[index]["name"] += "_invented_new"
        items.sort(key=lambda r: (r["kind"], r["name"]))
    refuse(encode(items), "unmapped_category" if fault != "doubled" else "cache_schema")


def test_extra_inventory_and_order():
    items = rows()
    items.append({**items[0], "name": "invented_extra"})
    items.sort(key=lambda r: (r["kind"], r["name"]))
    refuse(encode(items), "unmapped_category")
    items = rows()
    items[0], items[1] = items[1], items[0]
    refuse(encode(items), "cache_schema")


def test_science_exception_is_required_and_may_join_class_list():
    refuse(
        encode([r for r in rows() if r["name"] != "science_attraction"]),
        "unmapped_category",
    )
    assert read(categories=CATEGORIES + b"science_attraction,other\n") == read()


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"bad\n",
        b"\xff",
        (HEADER + '\n"unterminated').encode(),
        TABLE + b"\n",
        TABLE.replace(b"other,other,", b"other,other,extra,", 1),
    ],
)
def test_table_schema(data):
    refuse(data, "cache_schema")


@pytest.mark.parametrize("field", ["table", "categories", "venues"])
@pytest.mark.parametrize("value", [None, "text", 7, b"\xff", b"bad\n"])
def test_input_schema(field, value):
    supplied = {"table": TABLE, "categories": CATEGORIES, "venues": VENUES}
    supplied[field] = value
    with pytest.raises(MobilityRefusal, match=r"^cache_schema$"):
        read_place_groups(**supplied)


def test_grouped_venues_equal_cells_and_counts(tmp_path):
    result = read()
    original = bytes(VENUES)
    data = grouped_venues(VENUES, result)
    path = tmp_path / "venues.csv"
    path.write_bytes(data)
    loaded = load_venues(path)
    source = rows(VENUES)
    assert len(loaded) == len(source) == 2594
    mapping = dict(result.venue_groups)
    expected = Counter({group: 0 for group in GROUPS})
    for before, after in zip(source, loaded, strict=True):
        assert {k: v for k, v in before.items() if k != "category_group"} == {
            k: v for k, v in after.items() if k != "category_group"
        }
        assert after["category_group"] == mapping[before["category_group"]]
    for provider, count in Counter(r["category_group"] for r in source).items():
        expected[mapping[provider]] += count
    assert Counter(r["category_group"] for r in loaded) == expected
    assert VENUES == original


def test_grouped_venues_keep_an_order_that_is_not_sorted():
    # The list of today is sorted; only another order shows that nobody sorts it.
    header, *body = VENUES.splitlines(keepends=True)
    groups = read()
    _, *grouped = grouped_venues(VENUES, groups).splitlines(keepends=True)
    turned = grouped_venues(header + b"".join(reversed(body)), groups)
    assert turned == header + b"".join(reversed(grouped))
    assert grouped != list(reversed(grouped))


def test_unknown_venue_group():
    source = VENUES.replace(b"bar_and_nightlife", MARKER.encode(), 1)
    with pytest.raises(MobilityRefusal, match=r"^unmapped_category$"):
        grouped_venues(source, read())


@given(st.sampled_from(["\n", "\r\n"]), st.booleans(), st.booleans())
def test_raw_venue_fields_preserved(newline, quote, final_newline):
    key = 'invented,place"key\nsecond line' if quote else "invented-place"
    stream = io.StringIO(newline="")
    writer = csv.writer(
        stream,
        lineterminator=newline,
        quoting=csv.QUOTE_ALL if quote else csv.QUOTE_MINIMAL,
    )
    writer.writerow(["place_id", "category_group", "reviewer_role", "reviewed_on"])
    # Header spelling is fixed by the existing reader, so keep it unquoted.
    record = io.StringIO(newline="")
    csv.writer(
        record,
        lineterminator=newline,
        quoting=csv.QUOTE_ALL if quote else csv.QUOTE_MINIMAL,
    ).writerow([key, "bar_and_nightlife", "invented role", "2026-12-05"])
    raw = (
        ",".join(["place_id", "category_group", "reviewer_role", "reviewed_on"])
        + newline
        + record.getvalue()
    ).encode()
    if not final_newline:
        raw = raw[: -len(newline)]
    expected = raw.replace(
        b'"bar_and_nightlife"' if quote else b"bar_and_nightlife", b"entertainment"
    )
    assert grouped_venues(raw, read()) == expected


def test_markers_never_escape(monkeypatch):
    result = read()
    assert MARKER not in repr(result)
    assert not any(r.category in repr(result) for r in result.categories.rows)
    for fields, reason in [
        ({"name": MARKER}, "unmapped_category"),
        ({"place_group": MARKER}, "unknown_enum"),
    ]:
        items = rows(changed(**fields))
        items.sort(key=lambda r: (r["kind"], r["name"]))
        error = refuse(encode(items), reason)
        assert MARKER not in repr(error)
        assert error.__cause__ is None and error.__context__ is None
    import eii_custodian.mobility.place_groups as module
    from eii_custodian.publicdata.busyness.review import ReviewError

    def fail(*args, **kwargs):
        raise ReviewError(MARKER)

    monkeypatch.setattr(module, "load_venues", fail)
    for operation in [lambda: read(), lambda: grouped_venues(VENUES, result)]:
        with pytest.raises(MobilityRefusal, match=r"^cache_schema$") as caught:
            operation()
        assert MARKER not in repr(caught.value)
        assert caught.value.__cause__ is None and caught.value.__context__ is None


def test_bad_venue_and_result_types():
    for data in (None, b"bad\n", VENUES.replace(b"2026-12-05", b"bad-date", 1)):
        with pytest.raises(MobilityRefusal, match=r"^cache_schema$"):
            grouped_venues(data, read())
    with pytest.raises(MobilityRefusal, match=r"^cache_schema$"):
        grouped_venues(VENUES, None)
