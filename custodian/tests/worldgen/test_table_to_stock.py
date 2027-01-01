"""The stand-in loads as bytes and feeds the December stock; readers open nothing."""

from __future__ import annotations

import ast
import hashlib
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from custodian.tests.repository_root import repository_root
from custodian.tests.test_worldgen_register import read
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.worldgen.invented_register import loaded_bundle

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment.inputs import read_parameters
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.isic import load_isic

ROOT = repository_root(Path(__file__))
STANDIN = ROOT / "custodian/worldgen/calibration/standin"
ISIC = ROOT / "custodian/worldgen/isic_rev4.toml"
READERS = (
    ROOT / "custodian/src/eii_custodian/worldgen/calibration/table.py",
    ROOT / "custodian/src/eii_custodian/worldgen/calibration/declared.py",
)
FORBIDDEN_MODULES = frozenset({"os", "pathlib"})
FORBIDDEN_CALLS = frozenset({"open", "read_bytes", "read_text"})


def test_readers_open_nothing() -> None:
    for path in READERS:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in FORBIDDEN_MODULES
            if isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in FORBIDDEN_MODULES
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    assert func.id not in FORBIDDEN_CALLS
                if isinstance(func, ast.Attribute):
                    assert func.attr not in FORBIDDEN_CALLS


def test_standin_bytes_feed_december_stock(tmp_path: Path) -> None:
    declared_bytes = (STANDIN / "declared_format.json").read_bytes()
    declared = read_declaration(declared_bytes)
    isic = load_isic(ISIC)
    loaded = load_table(
        (STANDIN / "companies.csv").read_bytes(),
        (STANDIN / "workforce.csv").read_bytes(),
        declared_bytes,
        isic,
    )
    assert loaded.declared_format.sha256 == declared.sha256
    # The stand-in holds pooled workforce rows and no named cell for occupation 4,
    # so the stock needs licence weights. This invented table has named cells only.
    companies = (
        b"activity,area,size_band,companies\nA,national,s01_09,2\nB,national,s01_09,2\n"
    )
    workforce = (
        b"occupation_group,activity,size_band,employees,salary_level_qar\n"
        b"1,A,s01_09,3,14\n"
        b"2,A,s01_09,3,21\n"
        b"3,B,s01_09,3,28\n"
    )
    invented = b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"7"}'
    table = load_table(companies, workforce, invented, isic)
    registers = read(tmp_path)
    mapping = tmp_path / "bands.csv"
    mapping.write_bytes(
        (ROOT / "custodian/worldgen/register/size_bands.csv").read_bytes()
    )
    parameters = replace(
        read_parameters(ROOT / "custodian/worldgen/calibration_manifest.yaml"),
        dormant_share=Decimal(0),
    )
    keys = tuple("syn_" + key for key in "abcdefgh")
    groups = WorkerGroups(keys, tuple(Fraction(1, 8) for _ in keys), "d" * 64)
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
    result = build_december_stock(
        registers,
        table,
        parameters,
        mapping,
        groups,
        lineage,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(table),
    )
    assert result.stock
    loaded, _bundle, _pin, _cells = loaded_bundle(tmp_path)
    assert loaded is not None
