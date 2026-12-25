"""The release registry matches document 03 sections 7.2 and 7.3."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root

from eii_custodian.conformance.release_parse import parse_release_contract

ROOT = repository_root(Path(__file__).parent)
DOCUMENT = ROOT / "docs" / "03_DATA_CONTRACTS.md"
SNAPSHOT = (
    ROOT
    / "custodian"
    / "src"
    / "eii_custodian"
    / "conformance"
    / "release_registry.json"
)


def _drift(
    left: dict[str, dict[str, object]], right: dict[str, dict[str, object]]
) -> list[str]:
    """Names of tables whose class, key, columns, types or null rules differ."""
    found: list[str] = []
    for name in sorted(set(left) | set(right)):
        if (
            name not in left
            or name not in right
            or _signature(left[name]) != _signature(right[name])
        ):
            found.append(name)
    return found


def _signature(table: dict[str, object]) -> tuple[object, ...]:
    columns = table["columns"]
    listed = columns if isinstance(columns, list) else []
    return (
        table.get("class"),
        table.get("open"),
        tuple(table.get("key") or ()),
        tuple(
            (
                column.get("name"),
                column.get("logical"),
                column.get("null"),
                tuple(column.get("closed") or ()),
                column.get("low"),
                column.get("high"),
                column.get("pattern") or "",
                _condition(column.get("null_iff")),
                _condition(column.get("null_when")),
            )
            for column in listed
            if isinstance(column, dict)
        ),
    )


def _condition(value: object) -> tuple[object, ...] | None:
    if not isinstance(value, dict):
        return None
    listed = value.get("in")
    if not isinstance(listed, list):
        listed = value.get("not_in")
    values = tuple(listed) if isinstance(listed, list) else ()
    return (value.get("column"), values)


def test_the_registry_matches_sections_7_2_and_7_3() -> None:
    parsed = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert _drift(parsed, snapshot) == []


def test_executable_catalogue_matches_section_7_2() -> None:
    """The manifest gate must admit exactly the document's catalogue too."""
    from eii_custodian.conformance.constants import RELEASE_CATALOGUE
    from eii_custodian.conformance.release_parse import parse_catalogue

    assert RELEASE_CATALOGUE == frozenset(
        parse_catalogue(DOCUMENT.read_text(encoding="utf-8"))
    )


def test_a_removed_column_and_a_changed_type_are_drift() -> None:
    parsed = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))
    removed = deepcopy(parsed)
    columns = removed["presence_count"]["columns"]
    assert isinstance(columns, list)
    del columns[0]
    changed = deepcopy(parsed)
    target = changed["presence_count"]["columns"]
    assert isinstance(target, list)
    assert isinstance(target[0], dict)
    target[0]["logical"] = "bool"
    assert _drift(parsed, removed) == ["presence_count"]
    assert _drift(parsed, changed) == ["presence_count"]


def test_a_changed_closed_list_a_range_and_a_pattern_are_drift() -> None:
    parsed = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))
    closed = deepcopy(parsed)
    columns = closed["access_score"]["columns"]
    assert isinstance(columns, list)
    reason = next(
        column
        for column in columns
        if isinstance(column, dict) and column.get("name") == "suppression_reason_code"
    )
    assert isinstance(reason, dict)
    reason["closed"] = ["OTHER"]
    ranged = deepcopy(parsed)
    hour = ranged["presence_count"]["columns"]
    assert isinstance(hour, list)
    target = next(
        column
        for column in hour
        if isinstance(column, dict) and column.get("name") == "hour"
    )
    assert isinstance(target, dict)
    target["high"] = "22"
    assert _drift(parsed, closed) == ["access_score"]
    assert _drift(parsed, ranged) == ["presence_count"]
    patterned = deepcopy(parsed)
    project = patterned["fdi_projects"]["columns"]
    assert isinstance(project, list)
    key = next(
        column
        for column in project
        if isinstance(column, dict) and column.get("name") == "project_key"
    )
    assert isinstance(key, dict)
    key["pattern"] = "^wrong$"
    assert _drift(parsed, patterned) == ["fdi_projects"]


def _column(table: dict[str, object], name: str) -> dict[str, object]:
    columns = table["columns"]
    assert isinstance(columns, list)
    found = next(
        column
        for column in columns
        if isinstance(column, dict) and column.get("name") == name
    )
    assert isinstance(found, dict)
    return found


def _read() -> dict[str, dict[str, object]]:
    return parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))


# The day pattern the reader holds for the YYYY-MM-DD part of the three-precision form.
_DAY_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"

_FDI_ID_FIELDS = (
    "tech_level_id",
    "city_id",
    "world_region_id",
    "src_country_id",
    "fdi_sector_id",
    "src_world_region_id",
    "src_state_id",
    "function_id",
    "src_city_id",
    "sector_id",
    "state_id",
    "country_id",
    "parent_company_id",
    "project_type_id",
)

_FDI_TEXT_FIELDS = (
    "src_state_name",
    "freezone_name",
    "city_name",
    "state_name",
    "src_world_region_name",
    "country_name",
    "description",
    "parent_company_name",
    "naics_sub_sector_name",
    "src_city_name",
    "state_abbr",
    "world_region_name",
    "parent_company_website",
    "fdi_sector_name",
    "province",
)


def test_a_closed_pair_followed_by_a_colon_keeps_its_list() -> None:
    """Section 7.3: `(8 or 9: …)` is the closed pair 8, 9."""
    resolution = _column(_read()["grid_cell"], "resolution")
    assert resolution["closed"] == ["8", "9"]


def test_a_closed_list_followed_by_a_semicolon_keeps_its_names() -> None:
    """Section 7.3: names, then a semicolon and prose, stay the closed list."""
    indicator = _column(_read()["pub_establishment_size"], "indicator")
    assert indicator["closed"] == ["establishments", "employees", "compensation"]


def test_a_day_only_date_uses_the_day_pattern() -> None:
    """Section 7.3: a calendar date written `YYYY-MM-DD` alone uses the day pattern."""
    announced = _column(_read()["fdi_projects"], "announced")
    assert announced["pattern"] == _DAY_PATTERN


def test_two_names_joined_by_and_share_a_type_and_a_tail_names_its_fields() -> None:
    """Section 7.3 fdi_projects names the tail; DAT-142 refuses an unexpected field.

    The row says the remaining `_id` fields are non-null int and the text fields
    are nullable string: "and the other page fields under their own names
    (DAT-142)". DAT-142 says an unexpected field fails the fetch until a contract
    revision adds it, so the table is not an open tail.
    """
    table = _read()["fdi_projects"]
    named = {
        "project_id": ("int", "never"),
        "project_year": ("int", "nullable"),
        "project_month": ("int", "nullable"),
        "capex_currency": ("string", "nullable"),
        "lat": ("decimal(15,12)", "nullable"),
        "lng": ("decimal(15,12)", "nullable"),
        "tags": ("string", "nullable"),
    }
    for name, (logical, null) in named.items():
        column = _column(table, name)
        assert (column["logical"], column["null"]) == (logical, null), name
    for name in _FDI_ID_FIELDS:
        column = _column(table, name)
        assert (column["logical"], column["null"]) == ("int", "never"), name
    for name in _FDI_TEXT_FIELDS:
        column = _column(table, name)
        assert (column["logical"], column["null"]) == ("string", "nullable"), name
    assert table["open"] is False


def test_place_category_names_the_source_field_not_a_literal() -> None:
    """Section 7.3 pub_place and PUB-48 keep the source-given category."""
    from eii_custodian.conformance.release_parse import parse_segment

    columns, note = parse_segment("`category` string (`basic_category`)")
    assert note == ""
    assert columns[0]["closed"] == ()
    assert columns[0]["logical"] == "string"


def test_fsq_dates_share_the_document_type_and_null_rule() -> None:
    """Section 7.3 pub_place_fsq declares all three dates together."""
    from eii_custodian.conformance.release_parse import parse_segment

    columns, note = parse_segment(
        "`date_created`, `date_refreshed`, `date_closed` date "
        "(Y: as published, parsed from the file's text; "
        "null when the source leaves the field empty)"
    )
    assert note == ""
    assert [
        (column["name"], column["logical"], column["null"]) for column in columns
    ] == [
        ("date_created", "date", "nullable"),
        ("date_refreshed", "date", "nullable"),
        ("date_closed", "date", "nullable"),
    ]


def test_untyped_pair_shares_its_explicit_each_nullable_rule() -> None:
    """Section 7.3 fdi_projects: both crosswalk targets may be unmapped."""
    from eii_custodian.conformance.release_parse import parse_segment

    columns, note = parse_segment(
        "`municipality_code` and `place_key` (each Y: null when unmapped)"
    )
    assert note == ""
    assert [(c["name"], c["logical"], c["null"]) for c in columns] == [
        ("municipality_code", "string", "nullable"),
        ("place_key", "string", "nullable"),
    ]
    for name in ("municipality_code", "place_key"):
        assert _column(_read()["fdi_projects"], name)["null"] == "nullable"


@pytest.mark.parametrize("table", ["pub_investqa_page", "pub_population_municipality"])
def test_main_contract_additions_still_detect_planted_drift(table: str) -> None:
    """The new page contract and closed population dimensions are enforced."""
    parsed = _read()
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert _drift(parsed, snapshot) == []
    planted = deepcopy(snapshot)
    if table == "pub_investqa_page":
        del planted[table]
    else:
        _column(planted[table], "indicator")["closed"] = ["residents"]
    assert _drift(parsed, planted) == [table]
