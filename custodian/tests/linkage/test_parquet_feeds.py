"""A feed may hold its tables as Parquet, and an empty one always does."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from builders import write_parquet
from linkage_fixtures import (
    E_A,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    clean_world,
    link_work,
    one_establishment_world,
    salary_file,
    salary_record,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.conformance.schema_check import load_schema, parquet_type
from eii_custodian.linkage import link
from eii_custodian.linkage.refusals import LinkageRefusal

LINKED = ("linked_job_month.csv", "linked_resident_month.csv")
# Two invented pay files of one month, 0.8 seconds apart.
PAY_FILES = (
    (1, "10.00", "2026-01-31T00:00:00.100Z"),
    (2, "20.00", "2026-01-31T00:00:00.900Z"),
)


def _as_parquet(bundle: Path, contract: str, extra: tuple[str, ...] = ()) -> None:
    """Write every CSV table of one invented bundle again as Parquet."""
    listing = bundle / "feed_manifest.json"
    manifest = json.loads(listing.read_text(encoding="utf-8"))
    for item in manifest["tables"]:
        path = bundle / item["file"]
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            header = (*(reader.fieldnames or ()), *extra)
        schema = load_schema(contract, item["name"])
        types = {
            name: "VARCHAR" if name in extra else parquet_type(schema, name)
            for name in header
        }
        target = path.with_suffix(".parquet")
        write_parquet(
            target, header, [{**dict.fromkeys(extra, ""), **row} for row in rows], types
        )
        _list(item, target)
    listing.write_text(json.dumps(manifest), encoding="utf-8")


def _list(item: dict[str, object], path: Path) -> None:
    item["file"] = path.name
    item["format"] = "parquet"
    item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()


def _refusal(
    bundles: dict[str, Path], structure: tuple[RegisterMonth, ...], output: Path
) -> object:
    """The closed reason, with whatever the error still carries."""
    try:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    except LinkageRefusal as error:
        return error.reason, error.args, error.__cause__, error.__context__
    return "linked"


def test_parquet_tables_link_as_the_csv_tables_do(tmp_path: Path) -> None:
    outcomes: dict[str, tuple[object, list[bytes]]] = {}
    for form in ("csv", "parquet"):
        bundles, structure = clean_world(tmp_path / form / "in")
        if form == "parquet":
            for contract, bundle in bundles.items():
                _as_parquet(bundle, contract)
        output = tmp_path / form / "out"
        outcome = _refusal(bundles, structure, output)
        texts = [
            (output / name).read_bytes() if outcome == "linked" else b""
            for name in LINKED
        ]
        outcomes[form] = (outcome, texts)
    assert outcomes["csv"][0] == "linked"
    assert outcomes["parquet"] == outcomes["csv"]


@pytest.mark.parametrize("contract", ["employment.v1", "wages.v1", "residence.v1"])
def test_a_parquet_column_outside_the_contract_is_refused(
    tmp_path: Path, contract: str
) -> None:
    bundles, structure = clean_world(tmp_path / "in")
    _as_parquet(bundles[contract], contract, ("invented_extra",))
    outcome = _refusal(bundles, structure, tmp_path / "out")
    assert outcome == (
        "HEADER_OUTSIDE_SCHEMA",
        ("HEADER_OUTSIDE_SCHEMA",),
        None,
        None,
    )


def test_a_broken_parquet_table_is_refused_without_its_cause(tmp_path: Path) -> None:
    bundles, structure = clean_world(tmp_path / "in")
    bundle = bundles["residence.v1"]
    _as_parquet(bundle, "residence.v1")
    path = bundle / "residence.parquet"
    path.write_bytes(path.read_bytes()[:40])
    listing = bundle / "feed_manifest.json"
    manifest = json.loads(listing.read_text(encoding="utf-8"))
    _list(manifest["tables"][0], path)
    listing.write_text(json.dumps(manifest), encoding="utf-8")
    outcome = _refusal(bundles, structure, tmp_path / "out")
    assert outcome == ("ROW_SHAPE", ("ROW_SHAPE",), None, None)


def test_two_pay_files_within_one_second_are_refused_as_parquet(tmp_path: Path) -> None:
    """A Parquet instant is read in whole seconds; the later rate is not guessed."""
    found = {}
    for form in ("csv", "parquet"):
        bundles, structure = one_establishment_world(
            tmp_path / form / "in",
            files=[
                dict(salary_file(index, E_A, "2026-01", pay, "1"), file_created_at=at)
                for index, pay, at in PAY_FILES
            ],
            records=[
                salary_record(index, "1", P_STAYER, frequency="B", net=pay, basic=pay)
                for index, pay, _ in PAY_FILES
            ],
        )
        if form == "parquet":
            _as_parquet(bundles["wages.v1"], "wages.v1")
        output = tmp_path / form / "out"
        found[form] = (_refusal(bundles, structure, output), output.exists())
        if form == "csv":
            with (output / LINKED[0]).open(encoding="utf-8", newline="") as handle:
                rates = [row["basic_salary"] for row in csv.DictReader(handle)]
    assert found["csv"] == ("linked", True)
    assert rates == ["20.00"]
    assert found["parquet"] == (
        ("AMBIGUOUS_BASIC_RATE", ("AMBIGUOUS_BASIC_RATE",), None, None),
        False,
    )
