"""Agreements document 03 states between released values and the same release."""

import re

from eii_custodian.conformance.constants import PUBLIC_SPLIT_TABLES
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release_tables import (
    ASCII_DIGITS,
    PROTECTED,
    SITUATION_WINDOWS,
    SPAN,
)
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, object]
MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
_COHORT = ("stayers", "joiners", "leavers")
_MOVEMENT = {
    "presence_count": ("estimate", "low", "high"),
    "flow_hourly": ("estimate",),
    "presence_split": ("count",),
    "flow_split": ("count",),
}


def release_agreements(
    tables: dict[str, tuple[Row, ...]],
    manifest: Json,
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    """Agreements document 03 states between a released value and the same release."""
    units = {row.get("unit_id", ""): row for row in tables.get("release_unit", ())}
    _placement(tables, units, tally)
    _company(tables.get("register_company_list", ()), manifest, tally)
    _movement(tables, manifest, tally)
    _window_ends(tables, manifest, tally)
    _rule_agreement(tables.get("rules_version", ()), manifest, tally)
    _graph(tables, dependencies, tally)
    _breakdown(tables, tally)
    _traffic(tables.get("access_score", ()), tally)
    _index_threshold(tables, manifest, tally)


def _placement(
    tables: dict[str, tuple[Row, ...]], units: dict[str, Row], tally: Tally
) -> None:
    for name in ("resident_pay", "worker_pay", "occupation_pay"):
        for row in tables.get(name, ()):
            if row.get("wage_bill", "") == "":
                continue
            tier = units.get(row.get("unit_id", ""), {}).get("rule_tier", "")
            if (
                row.get("band_from") != "ALL"
                or row.get("band_to") != "ALL"
                or tier not in {"money", "quartile"}
            ):
                tally.once("DAT-127", "WAGE_PLACEMENT")
    _side(
        tables.get("resident_pay", ()),
        ("not_measured_count", "irregular_count"),
        "rp_housing_count",
        units,
        tally,
    )
    _side(
        tables.get("worker_pay", ()),
        ("deployed_elsewhere_count", "irregular_count"),
        "wp_site_count",
        units,
        tally,
    )
    for row in tables.get("home_area_share", ()):
        home = units.get(row.get("home_unit_id", ""))
        if home is not None and (
            home.get("unit_kind") != "municipality"
            or home.get("partition_id") != "ha_home"
        ):
            tally.once("DAT-127", "HOME_UNIT")
    for row in tables.get("month_change", ()):
        _cohort(row, units, tally)


def _side(
    rows: tuple[Row, ...],
    columns: tuple[str, ...],
    partition: str,
    units: dict[str, Row],
    tally: Tally,
) -> None:
    for row in rows:
        if all(row.get(column, "") == "" for column in columns):
            continue
        unit = units.get(row.get("unit_id", ""))
        bands = row.get("band_from") == "ALL" and row.get("band_to") == "ALL"
        if unit is None or not bands or unit.get("partition_id") != partition:
            tally.once("DAT-127", "SIDE_COUNT")


def _cohort(row: Row, units: dict[str, Row], tally: Tally) -> None:
    table_name = row.get("table_name", "")
    filled = [row.get(name, "") != "" for name in (*_COHORT, "stayer_wage_index")]
    if any(filled) and table_name not in {"resident_pay", "worker_pay"}:
        tally.once("DAT-137", "COHORT_TABLE")
    index = row.get("stayer_wage_index", "")
    unit = units.get(row.get("unit_id", ""))
    if index != "" and unit is not None:
        if unit.get("unit_kind") not in {"municipality", "national"}:
            tally.once("DAT-137", "INDEX_UNIT")
        if (
            unit.get("rule_tier") not in {"money", "quartile"}
            or row.get("status") != "published"
        ):
            tally.once("DAT-137", "INDEX_TIER")
    counts = [row.get(name, "") for name in _COHORT]
    published_pay = row.get("status") == "published" and table_name in {
        "resident_pay",
        "worker_pay",
    }
    if published_pay and counts == ["0", "0", "0"]:
        tally.once("DAT-137", "COHORT_ZERO")
    if published_pay and any(count in {"", "0"} for count in counts):
        tally.once("DAT-137", "COHORT_EMPTY")
    measure = row.get("measure", "")
    if table_name in {"home_area_share", "outlet_register"}:
        if measure != "none":
            tally.once("DAT-137", "MEASURE_TABLE")
    elif measure not in {"net", "basic"}:
        tally.once("DAT-137", "MEASURE_TABLE")


def _company(rows: tuple[Row, ...], manifest: Json, tally: Tally) -> None:
    window = manifest.get("window_period")
    end = window.split("/")[-1] if isinstance(window, str) and "/" in window else None
    for row in rows:
        if end is not None and row.get("period", "") != end:
            tally.once("DAT-140", "COMPANY_PERIOD")
        count = row.get("employee_count", "")
        code = row.get("suppression_reason_code", "")
        if count == "" and code != "CARRIED_FORWARD":
            tally.once("DAT-140", "COUNT_REASON")


def _movement(tables: dict[str, tuple[Row, ...]], manifest: Json, tally: Tally) -> None:
    base = _movement_base(tables.get("rules_version", ()), manifest)
    if base is None:
        return
    for name, fields in _MOVEMENT.items():
        for row in tables.get(name, ()):
            if row.get("status", "published") != "published":
                continue
            for field in fields:
                value = row.get(field, "")
                if value == "" or ASCII_DIGITS.fullmatch(value) is None:
                    continue
                if int(value) % base != 0:
                    tally.once("DAT-129", "ROUND_BASE")


def _movement_base(rows: tuple[Row, ...], manifest: Json) -> int | None:
    parameter = manifest.get("parameter_set")
    if not isinstance(parameter, str):
        return None
    for row in rows:
        if (
            row.get("parameter_set") == parameter
            and row.get("rule_code") == "round_movement"
        ):
            value = row.get("value", "")
            if ASCII_DIGITS.fullmatch(value) and int(value) > 0:
                return int(value)
    return None


def _window_ends(
    tables: dict[str, tuple[Row, ...]], manifest: Json, tally: Tally
) -> None:
    window = manifest.get("window_period")
    if not isinstance(window, str) or SPAN.fullmatch(window) is None:
        return
    periods = [
        row.get("period", "")
        for name, rows in tables.items()
        if name in PROTECTED and name != "month_change"
        for row in rows
        if MONTH.fullmatch(row.get("period", ""))
    ]
    if not periods:
        return
    start, end = window.split("/")
    if min(periods) != start or max(periods) != end:
        tally.once("DAT-136", "WINDOW_ENDS_MISMATCH")


def _rule_agreement(rows: tuple[Row, ...], manifest: Json, tally: Tally) -> None:
    if not rows:
        return
    bases: dict[str, str] = {}
    version = manifest.get("rules_version_id")
    parameter = manifest.get("parameter_set")
    for row in rows:
        if row.get("rules_version_id") != version:
            tally.once("DAT-129", "RULE_VERSION")
        code = row.get("rule_code", "")
        value = row.get("value", "")
        unit = row.get("unit", "")
        if code == "situation_windows" and (
            value != SITUATION_WINDOWS or unit != "canonical_json"
        ):
            tally.once("DAT-129", "RULE_VALUE")
        if code == "window_months" and (unit != "months" or not _positive(value)):
            tally.once("DAT-129", "RULE_VALUE")
        if code == "round_movement":
            if not _positive(value):
                tally.once("DAT-129", "RULE_VALUE")
            bases[row.get("parameter_set", "")] = value
        if (
            code == "export_parameter_set"
            and isinstance(parameter, str)
            and value != parameter
        ):
            tally.once("DAT-132", "PARAMETER_SET_MISMATCH")
    if _positive(bases.get("A", "")) and _positive(bases.get("B", "")):
        if int(bases["B"]) < int(bases["A"]):
            tally.once("DAT-129", "RULE_VALUE")


def _positive(value: str) -> bool:
    return ASCII_DIGITS.fullmatch(value) is not None and int(value) > 0


def _graph(
    tables: dict[str, tuple[Row, ...]],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    numbers = dependencies.register_numbers
    if numbers is None:
        return
    for name in ("graph_node", "graph_edge"):
        for row in tables.get(name, ()):
            for field in ("node_id", "code", "from_node_id", "to_node_id"):
                if row.get(field, "") in numbers:
                    tally.once("DAT-101", "REGISTER_CODE")


def _breakdown(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    for name, rows in tables.items():
        if name in PUBLIC_SPLIT_TABLES:
            continue
        for row in rows:
            value = row.get("breakdown_key", "")
            if "sex=" in value or "gender=" in value or "nationality_group=" in value:
                tally.once("DAT-141", "BREAKDOWN_DIMENSION")


def _index_threshold(
    tables: dict[str, tuple[Row, ...]], manifest: Json, tally: Tally
) -> None:
    """An index agrees with the exported set's own earner thresholds when they are counts."""
    parameter = manifest.get("parameter_set")
    if not isinstance(parameter, str):
        return
    rules = tables.get("rules_version", ())
    trend = _rule_count(rules, parameter, "min_earners_trend")
    money = _rule_count(rules, parameter, "min_earners_money")
    if trend is None or money is None:
        return
    for row in tables.get("month_change", ()):
        if row.get("stayer_wage_index", "") == "":
            continue
        stayers = _whole(row.get("stayers", ""))
        joiners = _whole(row.get("joiners", ""))
        leavers = _whole(row.get("leavers", ""))
        if (
            stayers is None
            or joiners is None
            or leavers is None
            or stayers <= trend
            or joiners < money
            or leavers < money
        ):
            tally.once("DAT-137", "INDEX_THRESHOLD")


def _rule_count(rows: tuple[Row, ...], parameter: str, code: str) -> int | None:
    for row in rows:
        if row.get("parameter_set") == parameter and row.get("rule_code") == code:
            value = row.get("value", "")
            if ASCII_DIGITS.fullmatch(value) is None:
                return None
            return int(value)
    return None


def _whole(value: str) -> int | None:
    if ASCII_DIGITS.fullmatch(value) is None:
        return None
    return int(value)


def _traffic(rows: tuple[Row, ...], tally: Tally) -> None:
    for row in rows:
        if row.get("traffic") == "hourly" and row.get("mode") != "drive":
            tally.once("DAT-139", "TRAFFIC_MODE")
