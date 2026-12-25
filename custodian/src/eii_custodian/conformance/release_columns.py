"""The inheritance pass for the release registry. Section 10 is read by the parser."""

from typing import Any

Column = dict[str, Any]


def _copy(column: dict[str, Any], inherited_from: str = "") -> dict[str, Any]:
    copied = dict(column)
    if inherited_from:
        copied["inherited_from"] = inherited_from
    return copied


def finish(
    catalogue: dict[str, dict[str, Any]], columns: dict[str, dict[str, Any]]
) -> None:
    """Fill inherited keys, repeated pay types and the Public source_id."""
    donors = {
        "presence_count": {
            str(col["name"]): col for col in columns["presence_count"]["columns"]
        },
        "resident_pay": {
            str(col["name"]): col for col in columns["resident_pay"]["columns"]
        },
        "flow_hourly": {
            str(col["name"]): col for col in columns["flow_hourly"]["columns"]
        },
    }
    for name, spec in columns.items():
        resolved: list[dict[str, Any]] = []
        for column in spec["columns"]:
            if column.get("inherit"):
                donor_name = (
                    "presence_count" if name == "presence_split" else "flow_hourly"
                )
                donor = donors[donor_name].get(str(column["name"]))
                place_table = donor_name
                if donor is None:
                    donor = donors["presence_count"].get(str(column["name"]))
                    place_table = "presence_count"
                place = f"7.3 {place_table}.{column['name']}"
                resolved.append(
                    _copy(donor, place) if donor is not None else _copy(column)
                )
            else:
                resolved.append(column)
        spec["columns"] = resolved
    for spec in columns.values():
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for column in spec["columns"]:
            if str(column["name"]) in seen:
                continue
            seen.add(str(column["name"]))
            unique.append(column)
        spec["columns"] = unique
    # flow_split was resolved before flow_hourly's own hour type was inherited.
    # A second pass copies time columns once presence_count's types are on flow_hourly.
    for name in (
        "flow_hourly",
        "traffic_hourly",
        "access_score",
        "presence_split",
        "flow_split",
    ):
        spec = columns[name]
        merged: list[dict[str, Any]] = []
        for column in spec["columns"]:
            donor = donors["presence_count"].get(str(column["name"]))
            if (
                donor is not None
                and column["name"] in {"day_type", "hour", "summer"}
                and (
                    column["logical"] == "string"
                    or (not column["closed"] and donor["closed"])
                )
            ):
                copied = _copy(donor, f"7.3 presence_count.{column['name']}")
                if column["logical"] != "string":
                    copied["logical"] = column["logical"]
                if column["range"]:
                    copied["range"] = column["range"]
                if column["closed"]:
                    copied["closed"] = column["closed"]
                if column.get("pattern"):
                    copied["pattern"] = column["pattern"]
                merged.append(copied)
            else:
                merged.append(column)
        spec["columns"] = merged
    for name in ("worker_pay", "occupation_pay"):
        for column in columns[name]["columns"]:
            donor = donors["resident_pay"].get(str(column["name"]))
            if donor is None:
                continue
            if column["name"] == "wage_bill" and column["logical"] == "string":
                column["logical"] = donor["logical"]
                column["null"] = donor["null"]
                column["inherited_from"] = f"7.3 resident_pay.{column['name']}"
            if column["name"] == "measure" and not column["closed"]:
                column["closed"] = donor["closed"]
                column["inherited_from"] = "7.3 resident_pay.measure"
    flow_kind = next(
        col
        for col in columns["presence_split"]["columns"]
        if col["name"] == "split_kind"
    )
    flow_status = next(
        col for col in columns["presence_split"]["columns"] if col["name"] == "status"
    )
    for column in columns["flow_split"]["columns"]:
        if column["name"] == "split_kind" and not column["closed"]:
            column["closed"] = flow_kind["closed"]
            column["inherited_from"] = "7.3 presence_split.split_kind"
        if column["name"] == "status" and not column["closed"]:
            column["closed"] = flow_status["closed"]
            column["inherited_from"] = "7.3 presence_split.status"
        if column.get("as_on") == "presence_split":
            donor = next(
                (
                    item
                    for item in columns["presence_split"]["columns"]
                    if item["name"] == column["name"]
                ),
                None,
            )
            if donor is not None:
                column["null"] = donor["null"]
                column["closed"] = donor["closed"]
                column["logical"] = donor["logical"]
                column["pattern"] = donor.get("pattern") or ""
                column["inherited_from"] = f"7.3 presence_split.{column['name']}"
    for column in columns["pub_register_snapshot"]["columns"]:
        if column["name"] == "registered_cell":
            column["null"] = "nullable"
    breakdown = next(
        (
            col
            for col in columns["fact_lineage"]["columns"]
            if col["name"] == "breakdown"
        ),
        None,
    )
    if breakdown is not None and breakdown["closed"]:
        mentions = {"month_change", "register_company_list"}
        breakdown["closed"] = tuple(
            name for name in breakdown["closed"] if name not in mentions
        )
    for name, meta in catalogue.items():
        if meta["class"] != "public":
            continue
        spec = columns[name]
        names = {str(col["name"]) for col in spec["columns"]}
        if "source_id" not in names:
            spec["columns"].append(
                {
                    "name": "source_id",
                    "logical": "string",
                    "null": "never",
                    "closed": (),
                    "range": None,
                    "pattern": "",
                    "null_iff": None,
                    "null_when": None,
                    "inherited_from": "7.3 Every Public table also has source_id",
                    "as_on": "",
                }
            )
