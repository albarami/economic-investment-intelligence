"""Complete invented-only name contributions, before any display selection."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import ClassVar

import pytest
from custodian.tests.repository_root import repository_root
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.name_inventory import Contribution
from eii_custodian.publicdata.places_fsq.assemble import (
    BuiltPlaces,
    Coverage,
    EligiblePlace,
    TableRow,
)
from eii_custodian.publicdata.places_fsq.names import NameCheck
from eii_custodian.publicdata.places_fsq.policy import DuplicateLink
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.names import inventory as inv
from eii_custodian.worldgen.register.labels import check_world_labels
from eii_custodian.worldgen.sealed import SealedWorldError, sha256

ROOT = repository_root(Path(__file__))
NAME = "SYN Zaqnufex"
ARABIC = "SYN زقنفوش"
TABLES = {
    "biz_register": ("pub_register_company", ("name_en", "name_ar")),
    "fc_register_file": ("pub_register_company", ("name_en", "name_ar")),
    "zone": ("zone", ("name_en", "name_ar")),
    "district": ("district", ("name_en", "name_ar")),
    "municipality": ("municipality", ("name_en", "name_ar")),
    "gazetteer": ("gazetteer", ("name_en", "name_ar", "aliases")),
    "pub_place": ("pub_place", ("name", "name_ar")),
    "pub_place_fsq": ("pub_place_fsq", ("name", "name_ar")),
    "pub_rail_plan": ("pub_rail_plan", ("name_en", "name_ar")),
    "pub_health_centre": ("pub_health_centre", ("name_en", "name_ar")),
    "pub_poi_comm": ("pub_poi_comm", ("name", "name_ar")),
    "pub_tender": (
        "pub_tender",
        ("buying_entity", "buying_entity_ar", "title", "title_ar"),
    ),
    "pub_venue_visits": ("pub_venue_visits", ("name_en", "name_ar")),
    "fdi_projects": ("fdi_projects", ("company", "parent_company_name")),
    "pub_dated_event": ("pub_dated_event", ("title", "location")),
    "pub_baci_country": ("pub_baci_country", ("source_name",)),
    "pub_gravity_country": ("pub_gravity_country", ("source_name",)),
    "pub_atlas_cpy_country": ("pub_atlas_cpy_country", ("source_name",)),
    "pub_atlas_cppy_country": ("pub_atlas_cppy_country", ("source_name",)),
    "venue_crosswalk": ("venue_crosswalk", ("published_name",)),
}
SOURCES = frozenset(TABLES) | {"fc_register", "company_web", "pub_venue_busyness"}


def names_from(source):
    if source == "pub_venue_busyness":
        return {"table": "pub_place", "columns": ("name", "name_ar"), "key": "place_id"}
    table, columns = TABLES[source]
    return {"table": table, "columns": columns}


def parts():
    return tuple(
        Contribution(
            source,
            (NAME, NAME),
            {"method": "syn", "names_from": names_from(source)}
            if source in TABLES or source == "pub_venue_busyness"
            else {"method": "syn"},
        )
        for source in sorted(SOURCES)
    )


def built_places():
    rows = tuple(
        TableRow(
            f"syn-{kind}",
            name,
            None,
            "",
            "",
            0,
            0,
            1,
            "syn-release",
            "syn-licence",
            None,
            None,
            "syn-closed" if kind == "closed" else None,
        )
        for kind, name in zip(
            ("closed", "duplicate", "unmapped", "shown"),
            (NAME, "SYN Qelvafex", "SYN Zunqafex", "SYN Wexnufex"),
            strict=True,
        )
    )
    eligible = (
        EligiblePlace(
            rows[-1], "syn-category", "syn-attribution", "a" * 64, "syn-release"
        ),
    )
    return BuiltPlaces(
        rows,
        eligible,
        (DuplicateLink(rows[1].fsq_place_id, "syn-main-place", 0, False),),
        (),
        Coverage(4, 0, 0, 0, 0, 1, 1, 1),
        NameCheck(True, ()),
        "syn-method",
        "syn-release",
    )


def register_body():
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("registration_number", "name_en", "name_ar", "point", "in_frame"))
    writer.writerows(
        [
            ("", NAME, ARABIC, "", ""),
            ("SYN-key", " SYN Qelvafex ", ARABIC, "", ""),
            ("SYN-key", NAME, ARABIC, "syn-point", "false"),
        ]
    )
    return stream.getvalue().encode()


def closed(call):
    with pytest.raises(SealedWorldError, match=r"^WORLD_NAME_INVENTORY$") as caught:
        call()
    error = caught.value
    assert error.args == ("WORLD_NAME_INVENTORY",)
    assert error.__cause__ is None
    assert error.__context__ is None
    for text in (str(error), repr(error), repr(error.args)):
        assert NAME not in text and ARABIC not in text


def test_t1_all_place_rows():
    built = built_places()
    result = inv.places_names(built)
    assert type(result) is Contribution
    assert result.source_id == "pub_place_fsq"
    assert result.names == tuple(row.name for row in built.rows)
    assert result.lineage["empty_names"] == 4


@pytest.mark.parametrize("source", ["biz_register", "fc_register_file"])
def test_t2_all_register_rows(source):
    body = register_body()
    result = inv.register_names(body, source, sha256(body))
    assert result.names == (NAME, ARABIC, " SYN Qelvafex ", ARABIC, NAME, ARABIC)
    assert result.lineage["sha256"] == sha256(body)


@pytest.mark.parametrize(
    "body",
    [
        b"name_en\nx\n",
        b"name_en,name_ar\nx,y,z\n",
        b"name_en,name_ar\nx\n",
        b"name_en,name_ar\n\xff,x\n",
        b'name_en,name_ar\n"unterminated,x\n',
        b"name_en,name_ar,name_en\nx,y,z\n",
        b"name_en,name_ar\n\n",
    ],
)
def test_t3_bad_register(body):
    closed(lambda: inv.register_names(body, "biz_register", sha256(body)))


def test_t3_digest_before_decode():
    class Unreadable(bytes):
        def decode(self, *args, **kwargs):
            pytest.fail("digest must refuse before decoding")

    body = Unreadable(register_body())
    closed(lambda: inv.register_names(body, "biz_register", "b" * 64))


def test_t3_wrong_digest():
    body = register_body()
    closed(lambda: inv.register_names(body, "biz_register", "b" * 64))


@pytest.mark.parametrize("source", sorted(TABLES))
def test_t4_each_table(source):
    _, columns = TABLES[source]
    row = dict.fromkeys(columns, NAME)
    lineage = {"method": "syn-method"}
    result = inv.table_names(source, [row, row], lineage)
    assert result.names == (NAME,) * (2 * len(columns))
    assert result.lineage["input"] is lineage
    assert result.lineage["empty_names"] == 0


@pytest.mark.parametrize("source", sorted(TABLES))
@pytest.mark.parametrize("fault", ["missing", "nontext"])
def test_t4_bad_column(source, fault):
    _, columns = TABLES[source]
    for column in columns:
        row = dict.fromkeys(columns, NAME)
        if fault == "missing":
            del row[column]
        else:
            row[column] = 1
        closed(lambda row=row: inv.table_names(source, [row], {}))


def test_t4_empty_names_counted():
    result = inv.table_names("pub_place", [{"name": None, "name_ar": " \t"}], {})
    assert result.names == ()
    assert result.lineage["empty_names"] == 2


def test_t4_each_gazetteer_alias_is_a_name():
    result = inv.table_names(
        "gazetteer",
        [
            {
                "name_en": NAME,
                "name_ar": None,
                "aliases": " SYN Qelvafex ; SYN Zunqafex ; SYN Qelvafex ",
            }
        ],
        {},
    )
    assert result.names == (NAME, " SYN Qelvafex ", " SYN Zunqafex ", " SYN Qelvafex ")


def test_t7_places_exact_type():
    class Pretender(BuiltPlaces):
        pass

    built = built_places()
    copied = Pretender(
        built.rows,
        built.eligible,
        built.duplicates,
        built.places,
        built.coverage,
        built.names,
        built.method,
        built.release,
    )
    closed(lambda: inv.places_names(copied))


def test_t7_register_rejects_other_valid_table():
    body = ("name,name_ar\n" + NAME + "," + ARABIC + "\n").encode()
    closed(lambda: inv.register_names(body, "pub_place", sha256(body)))


def test_t7_contribution_names_exact_tuple():
    values = list(parts())
    values[0] = replace(values[0], names=[NAME])
    closed(lambda: inv.world_names(values))


@pytest.mark.parametrize("source", sorted(SOURCES))
def test_t5_each_source_required(source):
    closed(lambda: inv.world_names(tuple(p for p in parts() if p.source_id != source)))


@pytest.mark.parametrize(
    "fault", ["duplicate", "unknown", "empty", "blank", "nontext", "wrong_type"]
)
def test_t5_bad_contribution(fault):
    values = list(parts())
    if fault == "duplicate":
        values.append(values[0])
    elif fault == "unknown":
        values.append(Contribution("syn-unknown", (NAME,), {}))
    elif fault == "empty":
        values[0] = replace(values[0], names=())
    elif fault == "blank":
        values[0] = replace(values[0], names=("", " \t"))
    elif fault == "nontext":
        values[0] = replace(values[0], names=(1,))
    else:

        class Pretender:
            source_id = values[0].source_id
            names = (NAME,)
            lineage: ClassVar[dict[str, object]] = {}

        values[0] = Pretender()
    closed(lambda: inv.world_names(values))


def test_t6_hidden_row_reaches_door(tmp_path):
    labels = tmp_path / "syn-labels.json"
    params = tmp_path / "syn-params.json"
    labels.write_text(json.dumps([NAME]))
    params.write_text(
        json.dumps(
            {
                "name.min_edit_distance": {
                    "status": "ASSUMED",
                    "value": 1,
                    "range": [1],
                    "sweep": [1],
                }
            }
        )
    )
    base = [
        replace(p, names=("SYN Omxvulpar",))
        for p in parts()
        if p.source_id != "pub_place_fsq"
    ]
    built = built_places()
    filtered = replace(built, rows=tuple(p.row for p in built.eligible))
    assert (
        check_world_labels(
            labels,
            params,
            inv.world_names([*base, inv.places_names(filtered)]),
            inv.REQUIRED_NAME_SOURCES,
        )
        is None
    )
    with pytest.raises(WorldRefusal, match=r"^name_collision$"):
        check_world_labels(
            labels,
            params,
            inv.world_names([*base, inv.places_names(built)]),
            inv.REQUIRED_NAME_SOURCES,
        )


def test_t7_results_hide_text_and_finished_parts_pass_unchanged():
    values = parts()
    assert NAME not in repr(values[0])
    result = inv.world_names(values)
    for original in values:
        assert next(p for p in result if p.source_id == original.source_id) is original
        assert NAME not in repr(original)
        assert NAME not in str(original)


def test_t7_parser_context_is_cleared():
    body = b"name_en,name_ar\n\xff," + NAME.encode() + b"\n"
    closed(lambda: inv.register_names(body, "biz_register", sha256(body)))


@pytest.mark.parametrize(
    "call",
    [
        lambda: inv.places_names(None),
        lambda: inv.register_names(
            register_body(), "syn-unknown", sha256(register_body())
        ),
        lambda: inv.table_names("syn-unknown", [], {}),
        lambda: inv.table_names("pub_place", [None], {}),
        lambda: inv.table_names("pub_place", [], None),
        lambda: inv.world_names(None),
    ],
    ids=[
        "places_type",
        "register_source",
        "table_source",
        "row_type",
        "lineage_type",
        "parts_type",
    ],
)
def test_t7_malformed_inputs_closed(call):
    closed(call)


@settings(max_examples=20, deadline=None, derandomize=True)
@given(
    st.lists(st.sampled_from([NAME, ARABIC, " SYN Qelvafex ", "", None]), max_size=12),
    st.permutations(tuple(sorted(SOURCES))),
)
def test_t8_parts_preserve_multiplicity_and_order(names, order):
    rows = [{"name": n, "name_ar": None} for n in names]
    whole = inv.table_names("pub_place", rows, {})
    middle = len(rows) // 2
    left = inv.table_names("pub_place", rows[:middle], {})
    right = inv.table_names("pub_place", rows[middle:], {})
    expected = tuple(n for n in names if n is not None and n.strip())
    assert whole.names == left.names + right.names == expected
    assert Counter(whole.names) == Counter(expected)
    by_id = {p.source_id: p for p in parts()}
    assert inv.world_names([by_id[s] for s in order]) == tuple(
        by_id[s] for s in sorted(SOURCES)
    )


def test_t9_mapping_matches_contract():
    assert dict(inv.TABLE_NAME_COLUMNS) == TABLES
    assert inv.REQUIRED_NAME_SOURCES == SOURCES
    assert type(inv.REQUIRED_NAME_SOURCES) is frozenset
    contract = (ROOT / "docs/03_DATA_CONTRACTS.md").read_text()
    section = contract.split("### 7.3 Columns", 1)[1].split("\n## 8.", 1)[0]
    for source, (table, columns) in TABLES.items():
        if source == "venue_crosswalk":
            header = (
                (ROOT / "custodian/publicdata/review/venue_crosswalk.csv")
                .open()
                .readline()
                .strip()
                .split(",")
            )
            assert set(columns) <= set(header)
        elif table == "pub_register_company":
            assert f"| `{table}` |" in section
            # Section 7.3 explicitly delegates the register card columns to document 04.
            register_contract = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text()
            assert all(f"`{column}`" in register_contract for column in columns)
        else:
            row = next(
                line
                for line in section.splitlines()
                if line.startswith(f"| `{table}` |")
            )
            assert all(f"`{column}`" in row for column in columns)


def label_door(tmp_path, label, contributions):
    labels = tmp_path / "syn-labels.json"
    params = tmp_path / "syn-params.json"
    labels.write_text(json.dumps([label]))
    entry = dict(status="ASSUMED", value=1, range=[1], sweep=[1])
    params.write_text(json.dumps({"name.min_edit_distance": entry}))
    by_source = {p.source_id: replace(p, names=("SYN Omxvulpar",)) for p in parts()}
    by_source.update((p.source_id, p) for p in contributions)
    return check_world_labels(
        labels,
        params,
        inv.world_names(list(by_source.values())),
        inv.REQUIRED_NAME_SOURCES,
    )


def venue_rows():
    return (
        [
            {"place_id": "venue:syn-b"},
            {"place_id": "venue:syn-a"},
            {"place_id": "venue:syn-b"},
            {"place_id": "venue:syn-a"},
        ],
        [
            {"place_id": "venue:syn-a", "name": NAME, "name_ar": ARABIC},
            {
                "place_id": "venue:syn-b",
                "name": " SYN Qelvafex ",
                "name_ar": "SYN قنفوش",
            },
        ],
    )


def test_b2_t1_tender_titles(tmp_path):
    row = {
        "buying_entity": "SYN Omxvulpar",
        "buying_entity_ar": "SYN قنفوش",
        "title": f"Supply for {NAME} materials",
        "title_ar": f"توريد إلى {ARABIC} مواد",
    }
    result = inv.table_names("pub_tender", [row], {})
    assert result.names == tuple(row.values())
    assert result.lineage["names_from"] == names_from("pub_tender")
    for label in (NAME, ARABIC):
        with pytest.raises(WorldRefusal, match=r"^name_collision$"):
            label_door(tmp_path, label, [result])
    empty = inv.table_names("pub_tender", [{**row, "title": "", "title_ar": None}], {})
    assert empty.names == (row["buying_entity"], row["buying_entity_ar"])
    assert empty.lineage["empty_names"] == 2


def test_b2_t2_busyness_resolves_once():
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
    busy, places = venue_rows()
    lineage = {"method": "syn-method"}
    result = inv.busyness_names(busy, places, lineage)
    assert result.source_id == "pub_venue_busyness"
    assert result.names == (" SYN Qelvafex ", "SYN قنفوش", NAME, ARABIC)
    assert result.lineage["input"] is lineage
    assert result.lineage["names_from"] == names_from("pub_venue_busyness")
    assert result.lineage["empty_names"] == 0
    assert NAME not in repr(result) and ARABIC not in str(result)


@pytest.mark.parametrize(
    "fault",
    [
        "missing_place",
        "duplicate_place",
        "busy_key_missing",
        "busy_key_type",
        "busy_key_empty",
        "busy_key_blank",
        "place_key_missing",
        "place_key_type",
        "place_key_empty",
        "place_key_blank",
        "empty_names",
        "key_as_name",
        "key_as_arabic_name",
        "name_missing",
        "arabic_missing",
        "name_type",
        "arabic_type",
        "busy_row_type",
        "place_row_type",
        "lineage_type",
        "busy_rows_type",
        "place_rows_type",
    ],
)
def test_b2_t3_busyness_refusals(fault):
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
    busy, places = venue_rows()
    lineage = {}
    if fault == "missing_place":
        places.pop()
    elif fault == "duplicate_place":
        places.append(dict(places[0]))
    elif fault == "empty_names":
        places[0].update(name=None, name_ar=" \t")
    elif fault in {"key_as_name", "key_as_arabic_name"}:
        places[0]["name" if fault == "key_as_name" else "name_ar"] = places[0][
            "place_id"
        ]
    elif fault in {"name_missing", "arabic_missing"}:
        del places[0]["name" if fault == "name_missing" else "name_ar"]
    elif fault in {"name_type", "arabic_type"}:
        places[0]["name" if fault == "name_type" else "name_ar"] = 1
    elif fault == "lineage_type":
        lineage = None
    elif fault == "busy_rows_type":
        busy = None
    elif fault == "place_rows_type":
        places = None
    elif fault in {"busy_row_type", "place_row_type"}:
        (busy if fault == "busy_row_type" else places)[0] = None
    else:
        row = busy[0] if fault.startswith("busy_") else places[0]
        if fault.endswith("missing"):
            del row["place_id"]
        else:
            row["place_id"] = {"type": 1, "empty": "", "blank": " \t"}[
                fault.rsplit("_", 1)[1]
            ]
    closed(lambda: inv.busyness_names(busy, places, lineage))


@pytest.mark.parametrize("key", ["", " \t", 1, None])
def test_b2_t3_bad_place_key_without_busy_rows(key):
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
    _, places = venue_rows()
    places[0]["place_id"] = key
    closed(lambda: inv.busyness_names([], places, {}))


@pytest.mark.parametrize("source", [*sorted(TABLES), "pub_venue_busyness"])
@pytest.mark.parametrize("fault", ["missing", "table", "columns", "extra", "key"])
def test_b2_t4_lineage_guard(source, fault):
    values = list(parts())
    index = next(i for i, p in enumerate(values) if p.source_id == source)
    lineage = dict(values[index].lineage)
    expected = dict(names_from(source))
    if fault == "missing":
        del lineage["names_from"]
    else:
        if fault == "table":
            expected["table"] = "syn-other-table"
        elif fault == "columns":
            expected["columns"] = expected["columns"][:-1]
        elif fault == "extra":
            expected["unexpected"] = "syn-extra"
        elif source == "pub_venue_busyness":
            expected["key"] = "syn-other-key"
        else:
            expected["key"] = "place_id"
        lineage["names_from"] = expected
    values[index] = replace(values[index], lineage=lineage)
    closed(lambda: inv.world_names(values))


@pytest.mark.parametrize("source", sorted(TABLES))
def test_b2_t4_readers_declare_columns(source):
    _, columns = TABLES[source]
    result = inv.table_names(source, [dict.fromkeys(columns, NAME)], {})
    assert result.lineage.get("names_from") == names_from(source)


def test_b2_t4_special_readers_declare_columns():
    body = register_body()
    for source in ("biz_register", "fc_register_file"):
        result = inv.register_names(body, source, sha256(body))
        assert result.lineage.get("names_from") == names_from(source)
    result = inv.places_names(built_places())
    assert result.lineage.get("names_from") == names_from("pub_place_fsq")


def test_b2_t4_finished_lineage_unchanged():
    values = parts()
    result = inv.world_names(values)
    for source in ("fc_register", "company_web"):
        original = next(p for p in values if p.source_id == source)
        assert "names_from" not in original.lineage
        assert next(p for p in result if p.source_id == source) is original


def test_b2_t5_handmade_keys_refused():
    values = [p for p in parts() if p.source_id != "pub_venue_busyness"]
    values.append(
        Contribution("pub_venue_busyness", ("venue:syn-a", "venue:syn-b"), {})
    )
    closed(lambda: inv.world_names(values))


def test_b2_t6_digit_name(tmp_path):
    result = inv.table_names("pub_place", [{"name": "42", "name_ar": None}], {})
    assert result.names == ("42",)
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
    busy = inv.busyness_names(
        [{"place_id": "venue:syn-numeric"}],
        [{"place_id": "venue:syn-numeric", "name": "42", "name_ar": None}],
        {},
    )
    assert busy.names == ("42",)
    assert busy.lineage["empty_names"] == 1
    body = b"name_en,name_ar\n42,\n"
    register = inv.register_names(body, "biz_register", sha256(body))
    assert register.names == ("42",)
    for contribution in (result, busy, register):
        error = fault_from(partial(label_door, tmp_path, "42", [contribution]))
        assert type(error) is WorldRefusal
        assert str(error) == "name_collision"


def test_b2_t6_digit_counter_case(tmp_path):
    result = inv.table_names("pub_place", [{"name": "42", "name_ar": None}], {})
    assert result.names == ("42",)
    body = b"name_en,name_ar\n42,\n"
    register = inv.register_names(body, "biz_register", sha256(body))
    assert register.names == ("42",)
    built = built_places()
    places = inv.places_names(replace(built, rows=(replace(built.rows[0], name="42"),)))
    assert places.names == ("42",)
    for contribution in (result, register, places):
        error = fault_from(partial(label_door, tmp_path, "42", [contribution]))
        assert type(error) is WorldRefusal
        assert str(error) == "name_collision"


@pytest.mark.parametrize("error_type", [TypeError, AttributeError, RuntimeError])
@pytest.mark.parametrize("reader", ["table", "register", "places", "world", "busy"])
def test_b2_t7_programming_faults_escape(monkeypatch, error_type, reader):
    error = error_type("syn-code-fault")

    def broken(*args, **kwargs):
        raise error

    if reader == "register":
        monkeypatch.setattr(inv, "sha256", broken)
        call = partial(
            inv.register_names, b"name_en,name_ar\nx,y\n", "biz_register", "a" * 64
        )
    elif reader == "places":
        monkeypatch.setattr(inv, "table_names", broken)
        call = partial(inv.places_names, built_places())
    elif reader == "world":

        class BrokenLineage(dict):
            def get(self, *args, **kwargs):
                raise error

        values = list(parts())
        values[0] = replace(values[0], lineage=BrokenLineage(values[0].lineage))
        call = partial(inv.world_names, values)
    else:

        class BrokenRow(dict):
            def __getitem__(self, key):
                raise error

        if reader == "table":
            call = partial(inv.table_names, "pub_place", [BrokenRow()], {})
        else:
            assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
            call = partial(inv.busyness_names, [BrokenRow()], [], {})
    assert fault_from(call) is error


def fault_from(call):
    try:
        call()
    except Exception as error:
        return error
    return None


@pytest.mark.parametrize(
    "call",
    [
        lambda: inv.table_names([], [], {}),
        lambda: inv.table_names("pub_place", None, {}),
        lambda: inv.table_names("pub_place", "", {}),
        lambda: inv.table_names("pub_place", b"", {}),
        lambda: inv.table_names("pub_place", {}, {}),
        lambda: inv.table_names("pub_place", [42], {}),
        lambda: inv.register_names("syn-not-bytes", "biz_register", "a" * 64),
        lambda: inv.register_names(b"", "biz_register", sha256(b"")),
        lambda: inv.register_names(register_body(), [], sha256(register_body())),
        lambda: inv.world_names(iter(parts())),
        lambda: inv.world_names([replace(parts()[0], source_id=[]), *parts()[1:]]),
        lambda: inv.world_names([replace(parts()[0], lineage=None), *parts()[1:]]),
    ],
    ids=[
        "source_type",
        "rows_type",
        "rows_text",
        "rows_bytes",
        "rows_mapping",
        "row_type",
        "body_type",
        "empty_register",
        "register_source_type",
        "sequence_type",
        "part_source_type",
        "part_lineage_type",
    ],
)
def test_b2_t7_wrong_inputs_closed(call):
    assert type(fault_from(call)) is SealedWorldError
    closed(call)


@settings(max_examples=20, deadline=None, derandomize=True)
@given(
    st.lists(st.sampled_from(["venue:syn-a", "venue:syn-b"]), min_size=1, max_size=15)
)
def test_b2_t2_hours_do_not_duplicate_names(keys):
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"
    _, places = venue_rows()
    rows = [{"place_id": key} for key in keys]
    whole = inv.busyness_names(rows, places, {})
    doubled = inv.busyness_names(rows + rows, reversed(places), {})
    assert whole.names == doubled.names
    assert len(whole.names) == 2 * len(set(keys))


def test_b2_t2_keeps_validated_names():
    assert hasattr(inv, "busyness_names"), "busy venue name reader is required"

    class ChangingRow(dict):
        def __getitem__(self, key):
            value = super().__getitem__(key)
            if key == "name":
                self[key] = self["place_id"]
            return value

    place = ChangingRow(place_id="venue:syn-once", name=NAME, name_ar=ARABIC)
    result = inv.busyness_names([{"place_id": "venue:syn-once"}], [place], {})
    assert result.names == (NAME, ARABIC)
    assert result.lineage["empty_names"] == 0
