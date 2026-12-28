"""Complete invented-only name contributions, before any display selection."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from dataclasses import replace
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
    "pub_tender": ("pub_tender", ("buying_entity", "buying_entity_ar")),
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


def parts():
    return tuple(
        Contribution(source, (NAME, NAME), {"method": "syn"})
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
        Contribution(s, ("SYN Omxvulpar",), {})
        for s in sorted(SOURCES)
        if s != "pub_place_fsq"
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
