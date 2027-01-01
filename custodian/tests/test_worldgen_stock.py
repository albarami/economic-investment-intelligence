"""Invented exact-cell December stock fixture (S4-T02 B7)."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_worldgen_register import read
from custodian.tests.worldgen.test_input_record import build as build_record

from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    CompanyCell,
    DeclaredFormat,
    WorkerGroups,
    WorkforceCell,
)
from eii_custodian.worldgen.employment.inputs import read_parameters
from eii_custodian.worldgen.employment.stock import (
    _band,
    _bands,
    build_december_stock,
    select_employers,
    validate_stock,
)
from eii_custodian.worldgen.input_record import CALIBRATION_ROLES


def stock_inputs(tmp_path: Path):
    """Hand over the base invented register, a value table, parameters and groups."""
    import hashlib

    registers = read(tmp_path)
    declared = DeclaredFormat(1, 1, Decimal(7), "a" * 64)
    table = CalibrationTable(
        companies=(CompanyCell("A", "national", "s01_09", 2, 1),),
        workforce=(
            WorkforceCell("1", "A", "s01_09", 3, Decimal(14), 1),
            WorkforceCell("2", "A", "s01_09", 3, Decimal(21), 2),
            WorkforceCell("3", "B", "s01_09", 1, Decimal(28), 3),
        ),
        sha256={"companies.csv": "b" * 64, "workforce.csv": "c" * 64},
        declared_format=declared,
        sections=("A", "B"),
    )
    root = repository_root(Path(__file__))
    parameters = replace(
        read_parameters(root / "custodian/worldgen/calibration_manifest.yaml"),
        dormant_share=Decimal(0),
    )
    mapping = tmp_path / "bands.csv"
    mapping.write_bytes(
        (root / "custodian/worldgen/register/size_bands.csv").read_bytes()
    )
    keys = tuple("syn_" + key for key in "abcdefgh")
    worker_groups = WorkerGroups(keys, tuple(Fraction(1, 8) for _ in keys), "d" * 64)
    public = {
        "publisher": "SYN publisher",
        "dataset": "SYN fixture",
        "licence": "SYN permission",
        "retrieved_at": "2025-01-01",
        "sha256": "a" * 64,
    }
    lineage = {
        "frame": {**public, "sha256": registers.frame_hash},
        "activity_map": {**public, "sha256": registers.hashes["activity_map"]},
        "size_map": {
            **public,
            "sha256": hashlib.sha256(mapping.read_bytes()).hexdigest(),
        },
    }
    return registers, table, parameters, mapping, worker_groups, lineage


def stock_record(table, sums=None, **changes):
    """Hand over an invented unsigned input record with the raw sums of a table.

    `sums` gives further raw sums by role and is laid over those of the table; a
    role without a sum, or with None, is absent. `changes` reach the builder of
    the record test.
    """
    held = {
        "companies": table.sha256["companies.csv"],
        "workforce": table.sha256["workforce.csv"],
        "declaration": table.declared_format.sha256,
        **(sums or {}),
    }
    files = tuple(
        (
            role,
            "absent"
            if held.get(role) is None
            else (f"/calibration/{role}", held[role]),
        )
        for role in sorted(CALIBRATION_ROLES)
    )
    return build_record(calibration_set=files, groups="absent", **changes)


def sidecar_before(folder: Path, table, record=None) -> bytes:
    """Give the bytes that december.json had while it held the raw sums of the table.

    The member that names the record is taken out and the three sums that went
    home to the record are laid back from the invented table, so a pin taken
    before the move still asks for every other byte of the file.
    """
    import hashlib
    import json

    from eii_custodian.worldgen.employment.stock import _canonical

    body = (folder / "december.json").read_bytes()
    sidecar = json.loads(body)
    # The bytes themselves: exactly the canonical form of the whole parsed file.
    assert body == _canonical(sidecar)
    closing = sidecar.pop("sha256")
    assert closing == hashlib.sha256(_canonical(sidecar)).hexdigest()
    record = stock_record(table) if record is None else record
    assert sidecar.pop("input_record") == {
        "build_identity_sha256": record.build_identity_sha256
    }
    home = {**table.sha256, "declared_format": table.declared_format.sha256}
    assert home.keys().isdisjoint(sidecar["input_hashes"])
    assert set(home.values()).isdisjoint(sidecar["input_hashes"].values())
    sidecar["input_hashes"].update(home)
    sidecar["sha256"] = hashlib.sha256(_canonical(sidecar)).hexdigest()
    return _canonical(sidecar)


def test_manifest_missing_and_invalid(tmp_path):
    import json

    import yaml

    root = repository_root(Path(__file__))
    raw = yaml.safe_load(
        (root / "custodian/worldgen/calibration_manifest.yaml").read_text()
    )
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(raw))
    parameters = read_parameters(path)
    assert str(parameters.dormant_share) == "0.15"
    for key in parameters.keys:
        changed = dict(raw)
        changed.pop(key)
        path.write_text(json.dumps(changed))
        with pytest.raises(ValueError, match="missing_calibration"):
            read_parameters(path)
    for entry in (
        {"status": "PRIVATE"},
        {"status": "ASSUMED", "value": 0},
        {"status": "ALIEN"},
    ):
        path.write_text(json.dumps({**raw, "emp.dormant_share": entry}))
        with pytest.raises(ValueError):
            read_parameters(path)
    path.write_text(json.dumps({**raw, "emp.monthly_open_rate": {"status": "ASSUMED"}}))
    with pytest.raises(ValueError, match="unknown_calibration"):
        read_parameters(path)


def test_eligibility_dormancy_and_financial_centre(tmp_path):
    registers = read(tmp_path)
    active, counts = select_employers(registers, Decimal(0), "SYN-seed")
    # Hand-worked: 12 biz rows, one issued after December, so 11 eligible biz.
    assert len(active) == 11
    assert counts["financial_centre_without_jobs"] == 2
    assert counts["drawn_dormant"] == 0
    assert all(r.source == "biz_register" and r.eligible for r in active)
    empty, counts = select_employers(registers, Decimal(1), "SYN-seed")
    assert not empty
    assert counts["drawn_dormant"] == 11


def test_complete_stock_exact_fixture(tmp_path):
    args = stock_inputs(tmp_path)
    result = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    # Hand-worked: table cells 3+3+1 = 7 workers on the base invented register.
    assert len(result.stock) == 7
    assert Counter(row["occupation_group"] for row in result.stock) == {
        "1": 3,
        "2": 3,
        "3": 1,
    }
    assert {row["salary_target_qar"] for row in result.targets} == {"14", "21", "28"}
    assert all(
        row["employer_sector"] == "private" and row["worksite_basis"] == "unknown"
        for row in result.stock
    )


def test_mapping_required_and_uncovered(tmp_path):
    args = stock_inputs(tmp_path)
    args[3].unlink()
    with pytest.raises(ValueError, match="missing_size_mapping"):
        build_december_stock(
            *args,
            seed="SYN-seed",
            destination=tmp_path / "out",
            input_record=stock_record(args[1]),
        )


@pytest.mark.parametrize(
    "field",
    [
        "place_key",
        "gazetteer_key",
        "fdi_project",
        "name",
        "lon",
        "lat",
        "coordinate",
        "street",
        "building",
        "sex",
        "worker_gender",
        "age",
        "origin",
        "language",
        "religion",
        "ethnicity",
        "nationality",
        "worksite_cell",
        "salary",
    ],
)
def test_forbidden_stock_fields(tmp_path, field):
    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(stock_inputs(tmp_path)[1]),
    )
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in result.stock
    }
    with pytest.raises(ValueError, match="stock_schema"):
        validate_stock(({**result.stock[0], field: "SYN-forbidden"},), register_keys)


def test_every_other_sector_of_the_contract_is_refused(tmp_path):
    inputs = stock_inputs(tmp_path)
    result = build_december_stock(
        *inputs,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(inputs[1]),
    )
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in result.stock
    }
    schema = load_schema("employment.v1", "employment_spell")
    sectors = set(schema["properties"]["employer_sector"]["enum"]) - {"private"}
    assert {"government_department", "government_company", "domestic"} <= sectors
    for sector in sorted(sectors):
        row = {**result.stock[0], "employer_sector": sector}
        with pytest.raises(ValueError, match=r"^non_private_sector$"):
            validate_stock((row,), register_keys)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("employer_sector", "other", "non_private_sector"),
        ("worksite_basis", "registered_address", "worksite_basis"),
        ("worksite_basis", "deployed_elsewhere", "worksite_basis"),
        ("person_id", "attribute-coded", "identifier_form"),
    ],
)
def test_closed_stock_values(tmp_path, field, value, reason):
    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(stock_inputs(tmp_path)[1]),
    )
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in result.stock
    }
    with pytest.raises(ValueError, match=reason):
        validate_stock(({**result.stock[0], field: value},), register_keys)
    with pytest.raises(ValueError, match="duplicate_person"):
        validate_stock((result.stock[0], result.stock[0]), register_keys)
    with pytest.raises(ValueError, match="ineligible_employer"):
        validate_stock((result.stock[0],), {})


def test_company_counts_do_not_target_stock(tmp_path):
    args = stock_inputs(tmp_path)
    changed = replace(
        args[1],
        companies=tuple(
            replace(c, companies=c.companies + 17) for c in args[1].companies
        ),
    )
    build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "one",
        input_record=stock_record(args[1]),
    )
    build_december_stock(
        args[0],
        changed,
        *args[2:],
        seed="SYN-seed",
        destination=tmp_path / "two",
        input_record=stock_record(changed),
    )
    for name in ("december_stock.csv", "december_salary_targets.csv", "december.json"):
        assert (tmp_path / "one" / name).read_bytes() == (
            tmp_path / "two" / name
        ).read_bytes()


@pytest.mark.parametrize("mode", ["known", "licences", "missing", "provenance"])
def test_pooled_allocation(tmp_path, mode):
    import hashlib
    import json

    args = list(stock_inputs(tmp_path))
    args[1] = replace(
        args[1],
        workforce=(
            *args[1].workforce,
            WorkforceCell("4", "*", "s01_09", 1, Decimal("35"), 4),
        ),
    )
    kwargs = {}
    if mode != "known":
        args[2] = replace(args[2], pooled_spread="licences")
        cache = tmp_path / "licences.json"
        cache.write_text(
            json.dumps(
                [
                    {
                        "lbldy": "SYN-area",
                        "rmz_lnsht_ltjry": "SYN-activity",
                        "lnsht_ltjry": "SYN-category",
                        "dd_lrkhs_lnsht": 3,
                    }
                ]
            )
        )
        kwargs = {
            "licence_cache": cache,
            "licence_hash": hashlib.sha256(cache.read_bytes()).hexdigest(),
            "licence_activity_map": {"SYN-activity": "A"},
        }
        if mode == "missing":
            kwargs = {}
        elif mode != "provenance":
            args[5]["lic_active"] = {
                **args[5]["frame"],
                "sha256": kwargs["licence_hash"],
            }
    if mode in ("missing", "provenance"):
        reason = (
            "missing_pooled_calibration"
            if mode == "missing"
            else "incomplete_source_chain"
        )
        with pytest.raises(ValueError, match=reason):
            build_december_stock(
                *args,
                seed="SYN-seed",
                destination=tmp_path / "out",
                **kwargs,
                input_record=stock_record(args[1]),
            )
    else:
        result = build_december_stock(
            *args,
            seed="SYN-seed",
            destination=tmp_path / "out",
            **kwargs,
            input_record=stock_record(args[1]),
        )
        # Hand-worked: 7 named workers plus 1 pooled worker.
        assert len(result.stock) == 8
        assert sum(r["activity"] == "*" for r in result.targets) == 1
        assert result.sidecar["pooled_sources"] == (
            ("activity_mix",) if mode == "known" else ("lic_active",)
        )


def test_duplicate_manifest_key_refuses(tmp_path):
    text = (
        repository_root(Path(__file__)) / "custodian/worldgen/calibration_manifest.yaml"
    ).read_text()
    path = tmp_path / "manifest.yaml"
    path.write_text(
        text
        + '\n"emp.dormant_share": {status: ASSUMED, value: "0.15", range: ["0.05", "0.30"], sweep: ["0.05", "0.15", "0.30"]}\n'
    )
    with pytest.raises(ValueError, match="duplicate_calibration"):
        read_parameters(path)


def test_unmapped_employers_cannot_fill_activity_cells(tmp_path):
    args = list(stock_inputs(tmp_path))
    args[0] = replace(
        args[0], rows=tuple(replace(r, section=None) for r in args[0].rows)
    )
    with pytest.raises(ValueError, match="no_company_for_activity"):
        build_december_stock(
            *args,
            seed="SYN-seed",
            destination=tmp_path / "out",
            input_record=stock_record(args[1]),
        )


def test_band_edges_and_straddles(tmp_path):
    path = tmp_path / "mapping.csv"
    path.write_text(
        "size_class,min_jobs,max_jobs,size_band\nempty,0,0,no_payroll\ntiny,1,3,s01_09\nlarger,4,,s10_49\n"
    )
    bands = _bands(path)
    assert [_band(n, bands) for n in (0, 1, 3, 4, 100)] == [
        "no_payroll",
        "s01_09",
        "s01_09",
        "s10_49",
        "s10_49",
    ]
    for changed in (
        "empty,0,1,no_payroll\ntiny,2,3,s01_09\n",
        "tiny,0,3,s01_09\n",
        "empty,0,0,no_payroll\ntiny,1,3,s01_09\nlarger,3,,s10_49\n",
    ):
        path.write_text("size_class,min_jobs,max_jobs,size_band\n" + changed)
        with pytest.raises(ValueError, match="size_class_straddle"):
            _bands(path)
    with pytest.raises(ValueError, match="uncovered_size_class"):
        _band(4, (("tiny", 1, 3, "s01_09"),))


@pytest.mark.parametrize("form", ["line_end", "member_order"])
def test_sidecar_before_asks_for_the_bytes_of_the_file(tmp_path, form):
    """U7: the old comparison looks at the bytes, not only at what they parse to."""
    import json

    args = stock_inputs(tmp_path)
    folder = tmp_path / "out"
    build_december_stock(
        *args,
        seed="SYN-seed",
        destination=folder,
        input_record=stock_record(args[1]),
    )
    path = folder / "december.json"
    written = path.read_bytes()
    before = sidecar_before(folder, args[1])
    parsed = json.loads(written)
    if form == "line_end":
        other = written + b"\n"
    else:
        first, second = list(parsed)[:2]
        turned = {second: parsed[second], first: parsed[first], **parsed}
        other = json.dumps(turned, ensure_ascii=True, separators=(",", ":")).encode()
    # The same members and values, and other bytes than the writer wrote.
    assert other != written and json.loads(other) == parsed
    path.write_bytes(other)
    refused = False
    try:
        sidecar_before(folder, args[1])
    except AssertionError:
        refused = True
    assert refused, "the old comparison passed bytes that the writer never wrote"
    path.write_bytes(written)
    assert sidecar_before(folder, args[1]) == before


def historical_activity_count_bytes(sidecar):
    """Check the added vault count, then compare all prior metadata bytes."""
    import hashlib

    from eii_custodian.worldgen.employment.stock import _canonical

    assert sidecar["counts"].pop("pending_activity") == 0
    sidecar.pop("sha256")
    sidecar["sha256"] = hashlib.sha256(_canonical(sidecar)).hexdigest()
    return _canonical(sidecar)
