"""Release manifest, inventory and row-shape checks from document 03 sections 7 and 8."""

import re
from typing import Any

from eii_custodian.conformance.constants import (
    EVENT_DAY_TYPES,
    ORDINARY_DAY_TYPES,
    PARAMETER_SET_RULES,
    RELEASE_CATALOGUE,
    SHARED_RULES,
    SUPPRESSION_CODES,
)
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release_tables import (
    ALLOW,
    ASCII_DIGITS,
    KEYS,
    PROTECTED,
    PUBLIC_ONLY_FORBIDDEN,
)
from eii_custodian.conformance.schema_check import document_errors, load_json_schema
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, Any]
SPAN = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])/[0-9]{4}-(0[1-9]|1[0-2])$")
DAY_TYPES = ORDINARY_DAY_TYPES | EVENT_DAY_TYPES
PROTECTED_ONLY = frozenset(
    {
        "parameter_set",
        "world_seed",
        "spare_seeds",
        "scenario_sha256",
        "window_period",
        "window_key",
        "protected_sha256",
        "contracts",
    }
)
EXTENSION_TABLES = frozenset(
    {
        "pub_venue_busyness",
        "pub_night_lights",
        "pub_place_fsq",
        "pub_pop_agesex_grid",
    }
)
PUBLIC_NAMES = frozenset(
    name
    for name in RELEASE_CATALOGUE
    if name.startswith("pub_")
    or name in {"fdi_projects", "zone_type", "access_score_grid"}
)
UNIT_FIELDS = {
    "resident_pay": ("unit_id",),
    "worker_pay": ("unit_id",),
    "home_area_share": ("work_unit_id", "home_unit_id"),
    "outlet_register": ("unit_id",),
    "occupation_pay": ("unit_id",),
    "month_change": ("unit_id",),
    "presence_count": ("unit_id",),
    "flow_hourly": ("origin_unit_id", "destination_unit_id"),
    "access_score": ("unit_id",),
}
COUNT_FIELDS = frozenset(
    {
        "earner_count",
        "not_measured_count",
        "irregular_count",
        "deployed_elsewhere_count",
        "outlet_count",
        "stayers",
        "joiners",
        "leavers",
        "employee_count",
        "estimate",
        "low",
        "high",
        "count",
    }
)


def required_tables(kind: str, dependencies: ReleaseDependencies) -> frozenset[str]:
    """Tables the release kind must hold, aside from the conditional ones."""
    names = set(RELEASE_CATALOGUE)
    if not dependencies.access_score_grid_named:
        names.discard("access_score_grid")
    names -= EXTENSION_TABLES
    if kind == "public_only":
        names -= PUBLIC_ONLY_FORBIDDEN
        # The producer writes it only from a verified accident selection.
        if not dependencies.accident_selection_verified:
            names.discard("pub_accident_zone")
    elif kind != "protected":
        return frozenset()
    return frozenset(names)


def manifest_accepted(document: Json, tally: Tally) -> bool:
    """Return whether the manifest matches section 8. Specific refusals are recorded."""
    schema = load_json_schema("release.v1", "manifest")
    errors = document_errors(schema, document)
    accepted = not errors
    if any(item.startswith("required:") for item in errors):
        tally.once("DAT-70", "MANIFEST_FIELD")
    kind = document.get("release_kind")
    if kind == "protected":
        accepted = (
            _window(document.get("window_period"), "window_period" in document, tally)
            and accepted
        )
        for field in PROTECTED_ONLY:
            if field not in document:
                tally.once("DAT-70", "MANIFEST_FIELD")
                accepted = False
    elif kind == "public_only" and any(field in document for field in PROTECTED_ONLY):
        tally.once("DAT-132", "PROTECTED_FIELD_ON_PUBLIC")
        accepted = False
    return accepted


def _window(value: object, present: bool, tally: Tally) -> bool:
    if not present:
        tally.once("DAT-136", "WINDOW_MISSING")
        return False
    if not isinstance(value, str) or SPAN.fullmatch(value) is None:
        tally.once("DAT-136", "WINDOW_MALFORMED")
        return False
    left, right = value.split("/")
    if _month_index(left) > _month_index(right):
        tally.once("DAT-136", "WINDOW_REVERSED")
        return False
    return True


def _month_index(text: str) -> int:
    year, month = text.split("-")
    return int(year) * 12 + int(month)


def inventory(
    kind: str,
    names: tuple[str, ...],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    """Refuse an empty list and any applicable table the manifest omits."""
    if not names:
        tally.once("DAT-70", "MISSING_TABLE")
        return
    required = required_tables(kind, dependencies)
    if any(name not in names for name in required):
        tally.once("DAT-70", "MISSING_TABLE")


def duplicate_names(names: tuple[str, ...], tally: Tally) -> None:
    if len(names) != len(set(names)):
        tally.once("DAT-70", "DUPLICATE_TABLE")


def units(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """DAT-72: applicable rows reference a published release unit."""
    status = {
        row.get("unit_id", ""): row.get("status", "")
        for row in tables.get("release_unit", ())
    }
    for name, fields in UNIT_FIELDS.items():
        for row in tables.get(name, ()):
            for field in fields:
                unit_id = row.get(field, "")
                if unit_id == "" or unit_id not in status:
                    tally.once("DAT-72", "UNIT_ABSENT")
                elif status[unit_id] != "published":
                    tally.once("DAT-72", "UNIT_WITHHELD")


def required_columns(name: str, header: set[str], tally: Tally) -> None:
    """A present table carries the columns its allowlist or key names."""
    required = ALLOW.get(name)
    if required is None:
        key = KEYS.get(name)
        required = frozenset(key) if key is not None else frozenset()
    missing = required - header
    if "period" in missing:
        tally.once("DAT-136", "PERIOD_MISSING")
        missing = missing - {"period"}
    if missing:
        tally.once("DAT-71", "MISSING_COLUMN")


def public_separation(name: str, header: set[str], tally: Tally) -> None:
    if name in PUBLIC_NAMES and any(_area_column(column) for column in header):
        tally.once("DAT-74", "UNIT_ON_PUBLIC")
    if name in PROTECTED and "zone_code" in header:
        tally.once("DAT-74", "ZONE_ON_PROTECTED")
    from eii_custodian.conformance.release_pass import further_column
    from eii_custodian.conformance.release_tables import REGISTRY

    table = REGISTRY.get(name)
    if table is None or not table.open or table.release_class != "public":
        return
    allowed = ALLOW.get(name, frozenset())
    for column in header:
        if column not in allowed:
            further_column(column, tally)


def _area_column(column: str) -> bool:
    folded = column.casefold()
    return folded == "unit_id" or folded.endswith("_unit_id")


def presence_shape(row: Row, tally: Tally) -> None:
    if row.get("day_type", "") not in DAY_TYPES:
        tally.once("DAT-138", "DAY_TYPE")
    if row.get("hour", "") not in {str(hour) for hour in range(24)}:
        tally.once("DAT-138", "HOUR_RANGE")
    if row.get("summer", "") not in {"true", "false"}:
        tally.once("DAT-76", "SUMMER_TYPE")
    for field in ("estimate", "low", "high"):
        value = row.get(field, "")
        if value != "" and ASCII_DIGITS.fullmatch(value) is None:
            tally.once("DAT-138", "COUNT_TYPE")


def count_shape(row: Row, tally: Tally) -> None:
    for field in COUNT_FIELDS:
        value = row.get(field, "")
        if value != "" and ASCII_DIGITS.fullmatch(value) is None:
            tally.once("DAT-75", "COUNT_TYPE")


def rules(rows: tuple[Row, ...], tally: Tally) -> None:
    """DAT-129: each applicable code once, and the pinned full-month value."""
    if not rows:
        tally.once("DAT-129", "RULE_SET")
        return
    expected = {("A", code) for code in PARAMETER_SET_RULES}
    expected |= {("B", code) for code in PARAMETER_SET_RULES}
    expected |= {("shared", code) for code in SHARED_RULES}
    found = [(row.get("parameter_set", ""), row.get("rule_code", "")) for row in rows]
    if set(found) != expected or len(found) != len(set(found)):
        tally.once("DAT-129", "RULE_SET")
    for row in rows:
        if row.get("rule_code") == "min_full_month_days" and (
            row.get("value") != "20" or row.get("unit") != "days"
        ):
            tally.once("DAT-129", "RULE_VALUE")


def suppression_codes() -> tuple[str, ...]:
    return tuple(sorted(SUPPRESSION_CODES))
