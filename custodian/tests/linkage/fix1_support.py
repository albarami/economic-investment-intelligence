"""Helpers for the fix-pass plants. Not collected as tests."""

import csv
import hashlib
import json
import re
from pathlib import Path

import pytest
from linkage_fixtures import INVENTED_LINK_KEY, WORKER_NATIONALITIES, link_work

from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage.publish import OUTPUT_NAMES

TOKEN = "ab" * 32
JOB_HEADER = (
    "month",
    "person_token",
    "group_token",
    "legal_entity_token",
    "establishment_token",
    "registered_cell",
    "occupation_code",
    "nationality_group",
    "net_salary",
    "basic_salary",
    "extra_income",
    "deductions",
    "working_days",
    "wage_status",
)
RESIDENT_HEADER = (
    "month",
    "person_token",
    "residence_cell",
    "cell_status",
    "housing_class",
    "group_token",
    "establishment_token",
    "net_salary",
)
TOKEN_COLUMNS = frozenset(
    {
        "person_token",
        "group_token",
        "legal_entity_token",
        "establishment_token",
    }
)
DOMAINS = {
    "linked_job_month": {
        "month": "pattern",
        "registered_cell": "integer",
        "occupation_code": "pattern",
        "nationality_group": "injected_list",
        "net_salary": "pattern",
        "basic_salary": "pattern",
        "extra_income": "pattern",
        "deductions": "pattern",
        "working_days": "integer",
        "wage_status": "closed_list",
    },
    "linked_resident_month": {
        "month": "pattern",
        "residence_cell": "integer",
        "cell_status": "closed_list",
        "housing_class": "closed_list",
        "net_salary": "pattern",
    },
}
HEX = re.compile(r"^[0-9a-f]{64}$")


def _job(**overrides: str) -> dict[str, str]:
    row = {
        "month": "2026-01",
        "person_token": TOKEN,
        "group_token": TOKEN,
        "legal_entity_token": TOKEN,
        "establishment_token": TOKEN,
        "registered_cell": "42",
        "occupation_code": "1111",
        "nationality_group": "invented_group_alpha",
        "net_salary": "1.00",
        "basic_salary": "1.00",
        "extra_income": "0.00",
        "deductions": "0.00",
        "working_days": "20",
        "wage_status": "linked",
    }
    row.update(overrides)
    return row


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _set_column(bundle: Path, file_name: str, column: str, value: str) -> None:
    path = bundle / file_name
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    index = rows[0].index(column)
    for row in rows[1:]:
        row[index] = value
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    _set_hash(bundle, file_name)


def _no_output(path: Path) -> None:
    if not path.exists():
        return
    names = {item.name for item in path.iterdir()}
    assert names.isdisjoint(OUTPUT_NAMES)
    assert not any(name.endswith(".staging") for name in names)


def _refuse(
    tmp_path: Path,
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
    groups: NationalityList = WORKER_NATIONALITIES,
) -> LinkageRefusal:
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            groups,
            work_parent=link_work(output),
        )
    _no_output(output)
    return caught.value


def _quiet(error: LinkageRefusal, marker: str) -> None:
    rendered = str(error) + repr(error)
    assert marker not in rendered
    assert error.__cause__ is None
    assert error.__context__ is None
    assert error.__suppress_context__ is True


def _fullwidth(text: str) -> str:
    return "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in text)


def _arabic(text: str) -> str:
    digits = "".join(chr(0x0660 + offset) for offset in range(10))
    return text.translate(str.maketrans("0123456789", digits))
