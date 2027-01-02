"""Files through real readers into December; invented inputs and test faults only."""

import json
import shutil
from collections import Counter
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import pytest
from custodian.tests.worldgen import join_sources
from custodian.tests.worldgen.join_sources import (
    SEED,
    _digest,
    build_stock,
    file_bytes,
    opened_inventory,
    read_identity,
    read_sources,
    watch_inputs,
    write_sources,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import invented_run
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import check_opened, compare, to_bytes
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register.reader import read_registers
from eii_custodian.worldgen.sealed import SealedWorldError


def test_files_reach_the_december_counts(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    inputs = read_sources(sources)
    # Employers: 12 A + 11 B = 23; one centre company remains outside the stock.
    assert Counter(row.source for row in inputs.registers.rows) == {
        "biz_register": 23,
        "fc_register": 1,
    }
    assert inputs.further.gender.status == "drawn"
    assert {row["cat"] for row in inputs.further.gender.table.rows} == {
        "syn_f",
        "syn_m",
    }
    stock = build_stock(inputs, tmp_path / "SYN-stock")
    # Jobs: A 12*9 + B (10*9 + 1*10) = 108 + 90 + 10 = 208.
    assert len(stock.stock) == 208
    assert len(stock.targets) == 208
    assert len({row["registration_number"] for row in stock.stock}) == 23
    assert stock.sidecar["counts"]["financial_centre_without_jobs"] == 1
    assert stock.sidecar["counts"]["with_jobs"] == 23
    assert Counter(row["activity"] for row in stock.targets) == {"A": 108, "B": 100}
    assert Counter(row["size_band"] for row in stock.targets) == {
        "s01_09": 198,
        "s10_49": 10,
    }
    assert {row["nationality_group"] for row in stock.stock} == {
        "syn_alpha",
        "syn_beta",
    }
    _joined_counts(inputs, stock)
    assert (
        inputs.words.lookup("licence_status", "biz_register", "Active").value
        == "active"
    )
    assert (
        inputs.words.lookup("licence_status", "fc_register", "SYN open status").value
        == "active"
    )
    assert (
        inputs.words.lookup(
            "establishment_nationality", "biz_register", "SYN establishment nationality"
        ).value
        == "syn_alpha"
    )
    # Two equal group weights, one whole, read from the group-list file.
    assert inputs.groups.keys == ("syn_alpha", "syn_beta")
    assert inputs.groups.weights == (Fraction(1, 2), Fraction(1, 2))
    assert inputs.groups.sha256 == _digest(sources.root / "groups.json")
    assert {tuple(row.values()) for row in inputs.further.nationality.rows} == {
        ("A", "syn_alpha", "54"),
        ("A", "syn_beta", "54"),
        ("B", "syn_alpha", "50"),
        ("B", "syn_beta", "50"),
    }
    for role, path in (
        ("activity_map", sources.activity),
        ("size_map", sources.root / "bands.csv"),
    ):
        assert inputs.lineage[role] == {
            "publisher": "SYN publisher",
            "dataset": "SYN join inputs",
            "licence": "SYN permission",
            "retrieved_at": "2027-01-01",
            "sha256": _digest(path),
        }
    assert inputs.lineage["frame"]["sha256"] == inputs.registers.frame_hash
    assert stock.sidecar["public_lineage"] == inputs.lineage
    assert stock.sidecar["input_record"] == {
        "build_identity_sha256": inputs.input_record.build_identity_sha256
    }
    calibration = json.loads(to_bytes(inputs.input_record))["calibration_set"]
    roles = {
        "companies": "companies.csv",
        "workforce": "workforce.csv",
        "declaration": "declared_format.json",
        "nationality_mix": "mix.csv",
        "gender_mix": "gender.csv",
        "salary_spread": "spread.csv",
    }
    assert set(calibration) == set(roles)
    for role, name in roles.items():
        assert calibration[role] == [
            "/world/inputs/" + name,
            _digest(sources.root / name),
        ]


def _joined_counts(inputs, stock) -> None:
    """Independent person/company join; all expected counts are worked here."""
    employers = {
        row.key: row for row in inputs.registers.rows if row.source == "biz_register"
    }
    outside = [row for row in inputs.registers.rows if row.source == "fc_register"]
    assert len(outside) == 1  # 24 register rows - 23 employers.
    assert outside[0].key not in {row["registration_number"] for row in stock.stock}
    assert inputs.parameters.financial_centre_jobs == "excluded"
    assert stock.sidecar["counts"]["financial_centre_without_jobs"] == len(outside)
    targets = {row["person_id"]: row for row in stock.targets}
    assert len(targets) == len(stock.targets) == 208  # 12*9 + 10*9 + 10.
    jobs = Counter(row["registration_number"] for row in stock.stock)
    assert set(jobs) == set(employers)
    assert {row["person_id"] for row in stock.stock} == targets.keys()
    assert len({row["person_id"] for row in stock.stock}) == len(stock.stock)
    assert sum(jobs.values()) == 208  # 12*9 + 10*9 + 1*10.
    measured = Counter()
    company_bands = Counter()
    for key, employer in employers.items():
        band = "s01_09" if jobs[key] == 9 else "s10_49"
        assert jobs[key] in (9, 10)
        company_bands[employer.section, band] += 1
        for row in stock.stock:
            if row["registration_number"] == key:
                target = targets[row["person_id"]]
                assert target["occupation_group"] == row["occupation_group"] == "1"
                assert (
                    target["activity"],
                    target["size_band"],
                    target["salary_target_qar"],
                ) == (employer.section, band, "3000")
                measured[employer.section, band] += 1
    # Employers: 12 A micro + 10 B micro + 1 B small = 23.
    assert company_bands == {
        ("A", "s01_09"): 12,
        ("B", "s01_09"): 10,
        ("B", "s10_49"): 1,
    }
    assert measured == {("A", "s01_09"): 108, ("B", "s01_09"): 90, ("B", "s10_49"): 10}
    assert {
        (c.activity, c.size_band): c.companies for c in inputs.table.companies
    } == company_bands
    assert {
        (c.activity, c.size_band): c.employees for c in inputs.table.workforce
    } == measured


def _register_readback(handed, reread) -> None:
    assert handed == reread, "register_readback"


def _table_readback(handed, reread) -> None:
    assert handed == reread, "workforce_readback"


def test_start_month_file_change_keeps_the_original_sum(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-original")
    other = write_sources(tmp_path / "SYN-changed", start_date="2025-02-01")
    table = "tables/pub_register_company.parquet"
    original_sum = _digest(sources.bundle / table)
    shutil.copyfile(other.bundle / table, sources.bundle / table)
    assert _digest(sources.bundle / table) != original_sum
    with pytest.raises(WorldRefusal, match=r"^register_bundle_table$"):
        read_registers(sources.bundle, sources.pin, sources.cells, sources.activity)


def test_start_month_typed_change_is_seen_by_second_reading(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    inputs = read_sources(sources)
    reread = read_registers(
        sources.bundle, sources.pin, sources.cells, sources.activity
    )
    _register_readback(inputs.registers, reread)
    first, *rest = inputs.registers.rows
    assert first.registration_issue_date == "2025-01-01"
    changed = replace(
        inputs.registers,
        rows=(replace(first, registration_issue_date="2025-02-01"), *rest),
    )
    assert changed.hashes == reread.hashes
    with pytest.raises(AssertionError, match=r"^register_readback\n"):
        _register_readback(changed, reread)


def _public(record) -> dict[str, str]:
    return dict(json.loads(to_bytes(record))["public_files"])


def test_another_valid_activity_map_has_another_identity(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    first = read_sources(sources)
    assert (
        _public(first.input_record)["/world/inputs/activity.json"]
        == first.registers.hashes["activity_map"]
        == _digest(sources.activity)
    )
    original = json.loads(sources.activity.read_bytes())
    sources.activity.write_text(
        json.dumps({" SYN crop ": "A", "SYN mineral": "B"}, sort_keys=True)
    )
    second = read_sources(sources)
    assert len(json.loads(sources.activity.read_bytes())) == len(original) == 2
    assert first.registers.rows == second.registers.rows
    assert (
        _public(second.input_record)["/world/inputs/activity.json"]
        == second.registers.hashes["activity_map"]
        == _digest(sources.activity)
    )
    assert compare(first.input_record, second.input_record) == "not equal"
    assert _public(first.input_record).keys() == _public(second.input_record).keys()
    first_public, second_public = (
        _public(first.input_record),
        _public(second.input_record),
    )
    assert {key for key in first_public if first_public[key] != second_public[key]} == {
        "/world/inputs/activity.json"
    }


def _admission(
    inputs, root: Path, monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    called = []

    def first_producer(*args, **kwargs):
        called.append("stock")
        raise AssertionError("first producer reached after invalid admission")

    monkeypatch.setattr(invented_run, "build_december_stock", first_producer)
    handed = SimpleNamespace(
        **vars(inputs),
        fit=None,
        scratch=root / "scratch",
        destination=root / "destination",
    )
    before = file_bytes(root)
    with pytest.raises(WorldRefusal, match=rf"^{reason}$"):
        invented_run.run_invented(handed)
    assert called == []
    assert file_bytes(root) == before
    assert not handed.scratch.exists() and not handed.destination.exists()


def test_one_unmarked_name_stops_before_the_first_producer(
    tmp_path, monkeypatch
) -> None:
    control = read_sources(write_sources(tmp_path / "SYN-control"))
    invented_run._require_invented(control)
    sources = write_sources(
        tmp_path / "SYN-inputs", first_name="Invented Unmarked Employer"
    )
    inputs = read_sources(sources)
    assert [
        row.name for row in inputs.registers.rows if not row.name.startswith("SYN ")
    ] == ["Invented Unmarked Employer"]
    _admission(inputs, tmp_path, monkeypatch, "invented_run_real_register")


def test_seed_with_one_more_letter_stops_without_writing(tmp_path, monkeypatch) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    inputs = read_sources(sources, seed=SEED + "a")
    _admission(inputs, tmp_path, monkeypatch, "invented_run_seed")


def test_changed_employee_count_under_old_sum_is_seen(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    inputs = read_sources(sources)
    reread = load_table(
        (sources.root / "companies.csv").read_bytes(),
        (sources.root / "workforce.csv").read_bytes(),
        (sources.root / "declared_format.json").read_bytes(),
        load_isic(sources.root / "isic.toml"),
    )
    _table_readback(inputs.table, reread)
    first, *rest = inputs.table.workforce
    assert first.employees == 108  # A's 12 employers * 9 jobs.
    changed = replace(inputs.table, workforce=(replace(first, employees=109), *rest))
    assert changed.sha256 == reread.sha256
    with pytest.raises(AssertionError, match=r"^workforce_readback\n"):
        _table_readback(changed, reread)


def test_declaration_sum_from_another_table_is_refused(tmp_path, monkeypatch) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    build_stock(read_sources(sources), tmp_path / "SYN-control-stock")
    digest = join_sources._digest
    donor_sum = digest(sources.root / "workforce.csv")
    with monkeypatch.context() as patch:
        patch.setattr(
            join_sources,
            "_digest",
            lambda path: (
                donor_sum if path.name == "declared_format.json" else digest(path)
            ),
        )
        record = read_identity(sources)
    inputs = read_sources(sources, record=record)
    with pytest.raises(WorldRefusal, match=r"^digest$"):
        build_stock(inputs, tmp_path / "SYN-stock")
    assert not (tmp_path / "SYN-stock").exists()


def test_another_valid_spread_changes_the_identity(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    first = read_sources(sources)
    spread = sources.root / "spread.csv"
    spread.write_bytes(spread.read_bytes().replace(b",p90,3400", b",p90,3500"))
    declaration = sources.root / "declared_format.json"
    document = json.loads(declaration.read_bytes())
    for entry in document["further_tables"]:
        if entry["role"] == "salary_spread":
            entry["sha256"] = _digest(spread)
    declaration.write_text(json.dumps(document))
    second = read_sources(sources)
    assert (
        len(first.further.salary.rows) == len(second.further.salary.rows) == 12
    )  # 2 activities * 2 bases * 3 percentiles.
    assert {row["pay"] for row in first.further.salary.rows if row["pct"] == "p90"} == {
        "3400"
    }
    assert {
        row["pay"] for row in second.further.salary.rows if row["pct"] == "p90"
    } == {"3500"}
    assert first.further.salary.sha256 != second.further.salary.sha256
    assert compare(first.input_record, second.input_record) == "not equal"
    a, b = (
        json.loads(to_bytes(x.input_record))["calibration_set"] for x in (first, second)
    )
    assert {role for role in a if a[role] != b[role]} == {
        "salary_spread",
        "declaration",
    }


def test_opened_files_and_identity_agree_in_both_directions(tmp_path: Path) -> None:
    sources = write_sources(tmp_path / "SYN-inputs")
    record = read_identity(sources)
    with watch_inputs(output=tmp_path / "SYN-stock") as opened:
        inputs = read_sources(sources, record=record)
        build_stock(inputs, tmp_path / "SYN-stock")
    inventory = opened_inventory(sources, opened)
    # Bundle pin + manifest + 2 tables, map + words + classification + bands,
    # manifest + groups + 3 calibration inputs + 3 further tables + schema = 17.
    assert len(inventory) == 17
    check_opened(record, inventory)
    # Reading alone leaves exactly the stock schema unread: 17 - 1 = 16.
    with watch_inputs() as without_stock:
        read_sources(sources, record=record)
    assert len(without_stock) == 16
    with pytest.raises(SealedWorldError, match=r"^RECORD_OPENED_MISSING$"):
        check_opened(record, opened_inventory(sources, without_stock))
    # A real extra open, absent from the earlier identity: 17 + 1 = 18.
    extra = sources.root / "SYN-unnamed.csv"
    extra.write_bytes(b"SYN not named\n")
    with watch_inputs(output=tmp_path / "SYN-stock-extra") as with_extra:
        inputs = read_sources(sources, record=record)
        build_stock(inputs, tmp_path / "SYN-stock-extra")
        assert extra.read_bytes() == b"SYN not named\n"
    assert len(with_extra) == 18
    with pytest.raises(SealedWorldError, match=r"^RECORD_OPENED_EXTRA$"):
        check_opened(record, opened_inventory(sources, with_extra))
    outside = tmp_path / "SYN-unexpected-input.csv"
    outside.write_bytes(b"SYN unexpected\n")
    with watch_inputs() as unexpected:
        assert outside.read_bytes() == b"SYN unexpected\n"
    with pytest.raises(AssertionError, match=r"^unexpected_input_open$"):
        opened_inventory(sources, unexpected)


def test_two_fresh_folders_and_another_seed(tmp_path: Path) -> None:
    first = write_sources(tmp_path / "SYN-first")
    second = write_sources(tmp_path / "SYN-second")
    assert first.root.resolve() != second.root.resolve(), "fresh_folders"
    assert file_bytes(first.root) == file_bytes(second.root)
    a, b = read_sources(first), read_sources(second)
    assert to_bytes(a.input_record) == to_bytes(b.input_record)
    stock_a = build_stock(a, tmp_path / "SYN-stock-first")
    stock_b = build_stock(b, tmp_path / "SYN-stock-second")
    assert file_bytes(tmp_path / "SYN-stock-first") == file_bytes(
        tmp_path / "SYN-stock-second"
    )
    third = write_sources(tmp_path / "SYN-third")
    c = read_sources(third, seed="SYN-418")
    stock_c = build_stock(c, tmp_path / "SYN-stock-third")
    assert stock_a.stock == stock_b.stock and stock_a.stock != stock_c.stock
    for inputs, stock in ((a, stock_a), (b, stock_b), (c, stock_c)):
        _joined_counts(inputs, stock)


@settings(max_examples=12, derandomize=True, database=None, deadline=None)
@given(month=st.integers(min_value=1, max_value=12))
def test_generated_start_month_survives_the_reader(
    tmp_path_factory, month: int
) -> None:
    folder = tmp_path_factory.mktemp("SYN-month")
    date = f"2025-{month:02d}-01"
    sources = write_sources(folder / "SYN-inputs", start_date=date)
    inputs = read_sources(sources)
    assert inputs.registers.rows[0].registration_issue_date == date
    _register_readback(inputs.registers, read_sources(sources).registers)
