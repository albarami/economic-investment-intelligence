"""Invented Atlas hierarchy: preserve dictionaries and admit leaf trade keys only."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.fixtures.atlas.invented import (
    bind_bodies,
    configuration,
    plain_bodies,
    write_files,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.atlas.config import AtlasError, Config, load_config
from eii_custodian.publicdata.atlas.parse import parse_files

MIXED = (("9", "1"), ("90", "2"), ("9001", "4"), ("900101", "6"), ("000001", "6"))


def level_input(rows=MIXED):
    raw = configuration()
    bodies = plain_bodies()
    member = next(item for item in raw["downloads"] if item["kind"] == "product")
    header = ["code", "level", "description", "revision"]
    member.update(
        header=header,
        withheld=["level"],
        level_column="level",
        rows=[len(rows), len(rows)],
    )
    next(item for item in raw["first_read_files"] if item["name"] == member["name"])[
        "observed_header"
    ] = header
    bodies[member["name"]] = (
        ",".join(header)
        + "\n"
        + "".join(
            f"{code},{level},Invented product,invented-HS-A\n" for code, level in rows
        )
    ).encode()
    return bind_bodies(raw, bodies), bodies


def parse_input(tmp_path, raw, bodies):
    output = tmp_path / "out"
    report = parse_files(
        write_files(tmp_path, bodies), Config.from_mapping(raw), output
    )
    return report, output


def test_l1_committed_widths_and_level_column():
    config = load_config()
    assert config.country_width == 3
    assert config.product_width == 6
    member = next(item for item in config.downloads if item.kind == "product")
    assert member.level_column == "product_level"
    assert "product_level" in member.withheld
    assert member.columns == {
        "product_hs92_code": "product_code",
        "product_name": "source_description",
    }


def test_l2_mixed_levels_keep_every_row(tmp_path):
    report, output = parse_input(tmp_path, *level_input())
    for table in ("pub_atlas_cpy_product", "pub_atlas_cppy_product"):
        records = [
            json.loads(line)
            for line in (output / f"{table}.jsonl").read_text().splitlines()
        ]
        assert len(records) == report["outputs"][table]["rows"] == len(MIXED)
        assert [record["product_code"] for record in records] == [
            code for code, _ in MIXED
        ]
        for record in records:
            assert set(record) == {
                "source_id",
                "source_version",
                "grain",
                "product_code",
                "source_description",
                "member_sha256",
                "hs_revision",
            }
            assert not {"1", "2", "4", "6"} & set(record.values())
    for grain in report["by_grain"].values():
        assert grain["coverage"][0]["missing_products"] == ["900101"]


@pytest.mark.parametrize(
    "index,cell,value",
    [
        (2, 0, "900"),
        *((2, 1, value) for value in ("04", " 4", "4.0", "x", "")),
        (0, 1, "0"),
        (3, 1, "7"),
        (3, 0, "9001"),
        (3, 0, "000001"),
    ],
    ids=[
        "width_not_level",
        "level_text_04",
        "level_text_space",
        "level_text_decimal",
        "level_text_x",
        "level_text_empty",
        "level_zero",
        "level_above_width",
        "duplicate_across_levels",
        "duplicate_same_level",
    ],
)
def test_l3_level_refusals(tmp_path, index, cell, value):
    rows = [list(row) for row in MIXED]
    if value == "7":
        rows[3][0] = "9001011"
    rows[index][cell] = value
    with pytest.raises(AtlasError, match=r"^dictionary_key$"):
        parse_input(tmp_path, *level_input(rows))


def test_l4_data_product_must_be_leaf(tmp_path):
    raw, bodies = level_input()
    bodies["invented-cpy.csv"] = bodies["invented-cpy.csv"].replace(b"000001", b"9001")
    with pytest.raises(AtlasError, match=r"^product_key$"):
        parse_input(tmp_path, bind_bodies(raw, bodies), bodies)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("country", "member_schema"),
        ("bound", "member_schema"),
        ("absent", "member_schema"),
        ("nonstring", "configuration_type"),
    ],
)
def test_l5_level_column_configuration_refusals(case, reason):
    raw, _ = level_input()
    member = next(
        item
        for item in raw["downloads"]
        if item["kind"] == ("country" if case == "country" else "product")
    )
    if case == "country":
        member["withheld"] = ["level"]
        member["header"] = [*member["header"], "level"]
        next(
            item for item in raw["first_read_files"] if item["name"] == member["name"]
        )["observed_header"] = member["header"]
    member["level_column"] = {
        "country": "level",
        "bound": "code",
        "absent": "unknown",
        "nonstring": 4,
    }[case]
    with pytest.raises(AtlasError, match="^" + reason + "$"):
        Config.from_mapping(raw)


def test_l6_no_level_column_keeps_strict_width(tmp_path):
    raw, bodies = configuration(), plain_bodies()
    parse_input(tmp_path / "valid", raw, bodies)
    bodies["invented-product.csv"] = bodies["invented-product.csv"].replace(
        b"000001", b"9001"
    )
    with pytest.raises(AtlasError, match=r"^dictionary_key$"):
        parse_input(tmp_path / "invalid", bind_bodies(raw, bodies), bodies)


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.text(alphabet="0123456789", min_size=1, max_size=6),
            st.text(alphabet="0123456789 +-x.", max_size=8),
        ),
        min_size=1,
        max_size=6,
        unique_by=lambda row: row[0],
    )
)
def test_generated_level_width_contract(rows):
    # A valid leaf keeps the trade fixtures unchanged; the oracle is text-only.
    rows = [row for row in rows if row[0] != "000001"] + [("000001", "6")]
    valid = all(
        level in ("1", "2", "3", "4", "5", "6") and len(code) == int(level)
        for code, level in rows
    )
    with TemporaryDirectory() as directory:
        if valid:
            report, _ = parse_input(Path(directory), *level_input(rows))
            assert report["outputs"]["pub_atlas_cpy_product"]["rows"] == len(rows)
        else:
            with pytest.raises(AtlasError, match=r"^dictionary_key$"):
                parse_input(Path(directory), *level_input(rows))
