"""Files for a small invented register/calibration crossing; no ambient inputs."""

from __future__ import annotations

import builtins
import hashlib
import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest
from custodian.tests.test_registers import commerce, csv_bytes, fc, geocode
from custodian.tests.test_worldgen_wages_guards import invented_set
from custodian.tests.worldgen.further_support import completed, table_bytes
from custodian.tests.worldgen.invented_register import stage_bundle, write_activity_map

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment.inputs import read_parameters
from eii_custodian.worldgen.employment.stock import build_december_stock, schema_path
from eii_custodian.worldgen.input_record import (
    CALIBRATION_ROLES,
    UnsignedInputRecord,
    build_identity,
)
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register.reader import read_registers
from eii_custodian.worldgen.register.words import HEADER, read_register_words

SEED = "SYN-417"
COMMIT = "a" * 40  # invented; the identity only needs the form


@dataclass(frozen=True)
class Sources:
    root: Path
    bundle: Path
    pin: Path
    cells: frozenset[int]
    activity: Path


def _register_files(
    first_name: str, start_date: str
) -> tuple[dict[str, bytes], dict[str, bytes]]:
    rows = [
        commerce(
            row_key="a" * 18 + chr(97 + index // 6) + chr(97 + index % 6),
            name_en=first_name if index == 0 else f"SYN Join Employer {index}",
            registration_number="",
            licence_number=str(97000 + index),
            registration_issue_date=start_date if index == 0 else "2025-01-01",
            registration_expiry_date="2027-01-01",
            business_category="SYN crop" if index < 12 else "SYN mineral",
        )
        for index in range(23)
    ]
    return {"establishments": csv_bytes("establishments", rows)}, {
        "companies": csv_bytes("companies", [fc()]),
        "geocoded": csv_bytes("geocoded", [geocode()]),
        "events": csv_bytes("events", []),
    }


def _calibration_files(root: Path) -> None:
    tables, original = invented_set()
    declaration = json.loads(original)
    tables["nationality_mix"] = (
        b"act,grp,n\nA,syn_alpha,54\nA,syn_beta,54\nB,syn_alpha,50\nB,syn_beta,50\n"
    )
    tables["gender_mix"] = (
        b"occ,act,cat,n\n1,A,syn_f,1\n1,A,syn_m,1\n1,B,syn_f,1\n1,B,syn_m,1\n"
    )
    tables["salary_spread"] += (
        tables["salary_spread"].split(b"\n", 1)[1].replace(b"A,", b"B,")
    )
    for entry in declaration["further_tables"]:
        entry.pop("sha256")
    declaration["further_tables"].append(
        {
            "role": "gender_mix",
            "file": "gender.csv",
            "columns": [
                {"name": name, "kind": kind}
                for name, kind in (
                    ("occ", "occupation_group"),
                    ("act", "activity"),
                    ("cat", "category"),
                    ("n", "whole"),
                )
            ],
        }
    )
    for entry in declaration["further_tables"]:
        (root / entry["file"]).write_bytes(tables[entry["role"]])
    (root / "declared_format.json").write_bytes(
        completed(declaration, tables, period="2025-12", population="covered_private")
    )
    (root / "companies.csv").write_bytes(
        b"activity,area,size_band,companies\n"
        b"A,national,s01_09,12\nB,national,s01_09,10\nB,national,s10_49,1\n"
    )
    (root / "workforce.csv").write_bytes(
        b"occupation_group,activity,size_band,employees,salary_level_qar\n"
        b"1,A,s01_09,108,3000\n1,B,s01_09,90,3000\n1,B,s10_49,10,3000\n"
    )


def write_sources(
    root: Path,
    *,
    first_name: str = "SYN Join Employer 0",
    start_date: str = "2025-01-01",
) -> Sources:
    root.mkdir()
    biz, centre = _register_files(first_name, start_date)
    bundle, pin, cells = stage_bundle(root, biz_files=biz, fc_files=centre)
    activity = write_activity_map(root, {"SYN crop": "A", "SYN mineral": "B"})
    _calibration_files(root)
    (root / "words.csv").write_bytes(
        table_bytes(
            HEADER,
            (
                (
                    "licence_status",
                    "biz_register",
                    "Active",
                    "SYN list",
                    "active",
                    "mapped",
                    "2027-01-01",
                ),
                (
                    "licence_status",
                    "fc_register",
                    "SYN open status",
                    "SYN list",
                    "active",
                    "mapped",
                    "2027-01-01",
                ),
                (
                    "establishment_nationality",
                    "biz_register",
                    "SYN establishment nationality",
                    "SYN list",
                    "syn_alpha",
                    "mapped",
                    "2027-01-01",
                ),
            ),
        )
    )
    (root / "groups.json").write_text(
        json.dumps({"keys": ["syn_alpha", "syn_beta"], "weights": ["1/2", "1/2"]})
    )
    (root / "isic.toml").write_text('[sections]\nA = ["01"]\nB = ["05"]\n')
    (root / "bands.csv").write_bytes(
        b"size_class,min_jobs,max_jobs,size_band\n"
        b"SYN micro,1,9,s01_09\nSYN small,10,49,s10_49\n"
    )
    manifest = {
        key: {"status": "ANCHORED", "value": value, "source_ids": [source]}
        for key, value, source in (
            ("emp.dormant_share", "0", "SYN fixture"),
            ("emp.financial_centre_jobs", "excluded", "SYN fixture"),
            ("emp.pooled_spread", "licences", "SYN fixture"),
            ("emp.input_activity_mix", "lic_active", "lic_active"),
        )
    }
    (root / "parameters.json").write_text(json.dumps(manifest))
    return Sources(root, bundle, pin, cells, activity)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sources(
    sources: Sources,
    *,
    seed: str = SEED,
    record: UnsignedInputRecord | None = None,
) -> SimpleNamespace:
    """Read disk bytes through the production readers; retain their returned values."""
    root = sources.root
    registers = read_registers(
        sources.bundle, sources.pin, sources.cells, sources.activity
    )
    words = read_register_words(root / "words.csv")
    isic = load_isic(root / "isic.toml")
    declared_bytes = (root / "declared_format.json").read_bytes()
    declared = read_declaration(declared_bytes)
    table = load_table(
        (root / "companies.csv").read_bytes(),
        (root / "workforce.csv").read_bytes(),
        declared_bytes,
        isic,
    )
    grant = SandboxGrant(frozenset({"SYN-calibration"}), "SYN-reader")
    further = load_further(
        {
            entry.role: (root / entry.file_name).read_bytes()
            for entry in declared.further
        },
        declared,
        isic,
        grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    group_path = root / "groups.json"
    raw_groups = json.loads(group_path.read_bytes())
    groups = WorkerGroups(
        tuple(raw_groups["keys"]),
        tuple(Fraction(weight) for weight in raw_groups["weights"]),
        _digest(group_path),
    )
    parameters = read_parameters(root / "parameters.json")
    record = record if record is not None else read_identity(sources, seed=seed)
    public = {
        "publisher": "SYN publisher",
        "dataset": "SYN join inputs",
        "licence": "SYN permission",
        "retrieved_at": "2027-01-01",
    }
    lineage = {
        role: {**public, "sha256": digest}
        for role, digest in (
            ("frame", registers.frame_hash),
            ("activity_map", registers.hashes["activity_map"]),
            ("size_map", _digest(root / "bands.csv")),
        )
    }
    return SimpleNamespace(
        registers=registers,
        words=words,
        table=table,
        parameters=parameters,
        size_mapping=root / "bands.csv",
        groups=groups,
        lineage=lineage,
        input_record=record,
        seed=seed,
        further=further,
        declared=declared,
    )


def read_identity(sources: Sources, *, seed: str = SEED) -> UnsignedInputRecord:
    """Hash the named inputs outside the independent reader observation window."""
    root = sources.root
    declared = read_declaration((root / "declared_format.json").read_bytes())
    calibration = {
        "companies": root / "companies.csv",
        "workforce": root / "workforce.csv",
        "declaration": root / "declared_format.json",
        **{entry.role: root / entry.file_name for entry in declared.further},
    }
    public = {
        sources.pin,
        sources.activity,
        sources.bundle / "manifest.json",
        *(sources.bundle / "tables").glob("*.parquet"),
        root / "words.csv",
        root / "isic.toml",
        root / "bands.csv",
    }

    def entry(path: Path) -> tuple[str, str]:
        return "/world/inputs/" + path.relative_to(root).as_posix(), _digest(path)

    return build_identity(
        command=("SYN-join-inputs",),
        public_files=tuple(
            sorted(
                [
                    *(entry(path) for path in public),
                    ("/world/code/stock.schema.json", _digest(schema_path())),
                ]
            )
        ),
        computed_entries="absent",
        calibration_manifest=entry(root / "parameters.json"),
        scenario="absent",
        scenario_places="absent",
        code_commit=COMMIT,
        seed=seed,
        calibration_set=tuple(
            (role, entry(calibration[role])) for role in sorted(CALIBRATION_ROLES)
        ),
        groups="absent",
        group_list=entry(root / "groups.json"),
        scale=Fraction(1),
        roots=frozenset({"world"}),
    )


def build_stock(inputs, destination: Path):
    """The positional and keyword handoff made by run_steps, without additions."""
    return build_december_stock(
        inputs.registers,
        inputs.table,
        inputs.parameters,
        inputs.size_mapping,
        inputs.groups,
        inputs.lineage,
        seed=inputs.seed,
        destination=destination,
        input_record=inputs.input_record,
    )


def file_bytes(root: Path) -> dict[str, bytes]:
    """Only the caller's invented folder, with relative names for comparison."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@contextmanager
def watch_inputs(*, output: Path | None = None) -> Iterator[set[Path]]:
    """Observe successful Python file opens, independently of the identity list.

    Identity hashing is done before entering. The readers take the actual open
    handles; a hash-only inventory cannot make an unread file appear here.
    """
    opened: set[Path] = set()

    def watch(real):
        def observed(file, mode="r", *args, **kwargs):
            handle = real(file, mode, *args, **kwargs)
            if isinstance(file, (str, Path)) and ("r" in mode or "+" in mode):
                path = Path(file).resolve()
                if output is None or not path.is_relative_to(output.resolve()):
                    opened.add(path)
            return handle

        return observed

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, "open", watch(builtins.open))
        patch.setattr(io, "open", watch(io.open))
        yield opened


def opened_inventory(
    sources: Sources, opened: set[Path]
) -> tuple[tuple[str, str], ...]:
    """Name observed paths only; never enumerate the identity to decide the set."""
    assert all(
        path.is_relative_to(sources.root.resolve()) or path == schema_path().resolve()
        for path in opened
    ), "unexpected_input_open"
    return tuple(
        sorted(
            (
                "/world/code/stock.schema.json"
                if path == schema_path().resolve()
                else "/world/inputs/"
                + path.relative_to(sources.root.resolve()).as_posix(),
                _digest(path),
            )
            for path in opened
        )
    )
