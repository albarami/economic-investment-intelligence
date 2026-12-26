"""Closed schemas of the two linked tables."""

import json
from functools import cache
from typing import cast

from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.schema_check import Schema, header_names
from eii_custodian.linkage.refusals import raise_named

JOB_TABLE = "linked_job_month"
RESIDENT_TABLE = "linked_resident_month"
FORBIDDEN_COLUMNS = frozenset({"sex", "gender", "age", "name", "nationality"})


@cache
def linked_schema(table: str) -> Schema:
    """Load one linked-table schema from custodian/linkage."""
    path = repository_root() / "custodian" / "linkage" / f"{table}.schema.json"
    reason = ""
    loaded: object = None
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        reason = "SCHEMA_REJECTED"
    except OSError:
        reason = "IO_FAILURE"
    else:
        try:
            loaded = json.loads(text)
        except json.JSONDecodeError:
            reason = "SCHEMA_REJECTED"
    if reason or not isinstance(loaded, dict):
        raise_named(reason or "SCHEMA_REJECTED")
    return cast(Schema, loaded)


def linked_header(table: str) -> tuple[str, ...]:
    """Column order is the order of the schema properties."""
    return header_names(linked_schema(table))
