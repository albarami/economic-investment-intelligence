import csv
import hashlib
import io
import json
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record

from eii_custodian.worldgen.calibration.values import WorkerGroups, WorkforceCell
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    _expand_pooled,
    _write_seam,
    build_december_stock,
    read_december_stock,
)
from eii_custodian.worldgen.employment.streams import stream as original_stream


def refuses(
    expected: str, function: Callable[..., Any], *args: Any, **kwargs: Any
) -> None:
    with pytest.raises(WorldRefusal) as caught:
        function(*args, **kwargs)
    assert str(caught.value) == expected


def fixture(tmp_path: Path) -> tuple[Any, ...]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    return stock_inputs(tmp_path)


def cell(
    occupation: str,
    activity: str,
    band: str,
    employees: int,
    row: int,
) -> WorkforceCell:
    return WorkforceCell(occupation, activity, band, employees, Decimal(14), row)


def pooled_table(args: tuple[Any, ...], cells: tuple[WorkforceCell, ...]) -> Any:
    return replace(
        args[1],
        workforce=cells,
        sections=tuple(sorted({c.activity for c in cells if c.activity != "*"})),
    )


def build(args: tuple[Any, ...], destination: Path, seed: str = "SYN") -> Any:
    return build_december_stock(
        *args, seed=seed, destination=destination, input_record=stock_record(args[1])
    )


def test_builder_duplicate_and_name_source_refusals(tmp_path: Path) -> None:
    args = list(fixture(tmp_path))
    args[0] = replace(args[0], rows=(*args[0].rows, args[0].rows[0]))
    refuses("duplicate_row_key", build, tuple(args), tmp_path / "out")


@pytest.mark.parametrize(
    "key,mode,expected",
    [
        ("frame", "missing", "incomplete_source_chain"),
        ("activity_map", "blank", "incomplete_source_chain"),
        ("size_map", "malformed", "incomplete_source_chain"),
        ("frame", "mismatch", "frame_hash"),
        ("activity_map", "mismatch", "source_hash"),
        ("size_map", "mismatch", "source_hash"),
    ],
)
def test_builder_public_lineage_refusals(
    tmp_path: Path, key: str, mode: str, expected: str
) -> None:
    args = list(fixture(tmp_path))
    lineage = {name: dict(value) for name, value in args[5].items()}
    args[5] = lineage
    if mode == "missing":
        del lineage[key]
    elif mode == "blank":
        lineage[key]["publisher"] = ""
    elif mode == "malformed":
        lineage[key]["sha256"] = "Z" * 64
    else:
        lineage[key]["sha256"] = "b" * 64
    refuses(expected, build, tuple(args), tmp_path / "out")


def licence_arguments(args: list[Any], tmp_path: Path) -> dict[str, Any]:
    args[1] = pooled_table(
        tuple(args),
        (*args[1].workforce, cell("4", "*", "s01_09", 1, 4)),
    )
    args[2] = replace(args[2], pooled_spread="licences")
    cache = tmp_path / "licences.json"
    cache.write_text(json.dumps([licence_row("SYN-code", 1)]))
    digest = hashlib.sha256(cache.read_bytes()).hexdigest()
    lineage = {name: dict(value) for name, value in args[5].items()}
    lineage["lic_active"] = {**lineage["frame"], "sha256": digest}
    args[5] = lineage
    return {
        "licence_cache": cache,
        "licence_hash": digest,
        "licence_activity_map": {"SYN-code": "A"},
    }


def licence_row(code: Any, count: Any) -> dict[str, Any]:
    return {
        "lbldy": "SYN-area",
        "rmz_lnsht_ltjry": code,
        "lnsht_ltjry": "SYN-category",
        "dd_lrkhs_lnsht": count,
    }


@pytest.mark.parametrize("mode", ["missing", "blank", "mismatch"])
def test_builder_licence_lineage_refusals(tmp_path: Path, mode: str) -> None:
    args = list(fixture(tmp_path))
    kwargs = licence_arguments(args, tmp_path)
    if mode == "missing":
        del args[5]["lic_active"]
    elif mode == "blank":
        args[5]["lic_active"]["dataset"] = ""
    else:
        args[5]["lic_active"]["sha256"] = "b" * 64
    with pytest.raises(WorldRefusal) as caught:
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / "out",
            **kwargs,
            input_record=stock_record(args[1]),
        )
    assert str(caught.value) == "incomplete_source_chain"


def test_builder_counts_legal_continuation_and_input_hash_keys(tmp_path: Path) -> None:
    args = list(fixture(tmp_path))
    row = next(item for item in args[0].rows if item.section == "A")
    mapped = tuple(
        replace(row, key=f"SYN-legal-{index}", legal_key=f"SYN-legal-{index}")
        for index in range(2)
    )
    unmapped = replace(
        row,
        key="SYN-unmapped",
        legal_key="SYN-unmapped",
        section=None,
    )
    args[0] = replace(args[0], rows=(*mapped, unmapped))
    args[1] = pooled_table(
        tuple(args),
        (
            cell("1", "A", "s01_09", 1, 1),
            cell("2", "A", "s01_09", 1, 2),
            cell("3", "A", "s01_09", 1, 3),
        ),
    )
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\n"
        "SYN-empty,0,0,no_payroll\nSYN-small,1,2,s01_09\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    result = build(tuple(args), tmp_path / "out")
    assert result.sidecar["counts"]["with_jobs"] == 2
    assert result.sidecar["counts"]["not_dormant_without_jobs"] == 1
    assert result.sidecar["counts"]["unmapped_companies"] == 1
    assert result.sidecar["continuation"]["L"]["counter"] == 3
    assert set(result.sidecar["input_hashes"]) == {
        *args[0].hashes,
        "worker_groups",
        "manifest",
        "size_mapping",
    }
    # The sums of the table and of the declaration left for the record: the
    # identity of the record stands in their place.
    assert dict(result.sidecar["input_record"]) == {
        "build_identity_sha256": stock_record(args[1]).build_identity_sha256
    }
    assert not {*args[1].sha256.values(), args[1].declared_format.sha256} & {
        *result.sidecar["input_hashes"].values()
    }


def test_builder_seed_changes_identifiers(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    first = build(args, tmp_path / "one", "SYN-one")
    second = build(args, tmp_path / "two", "SYN-two")
    assert first.stock[0]["person_id"] != second.stock[0]["person_id"]
    assert first.stock[0]["establishment_id"] != second.stock[0]["establishment_id"]


def test_nationality_draw_boundaries_stream_and_denominator(
    tmp_path: Path, monkeypatch: Any
) -> None:
    args = list(fixture(tmp_path))
    row = next(item for item in args[0].rows if item.section == "A")
    args[0] = replace(args[0], rows=(row,))
    args[1] = pooled_table(tuple(args), (cell("1", "A", "s01_09", 1, 1),))
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\n"
        "SYN-empty,0,0,no_payroll\nSYN-small,1,1,s01_09\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    keys = args[4].keys
    weights = tuple(
        Fraction(1, 3) if key in ("syn_a", "syn_b", "syn_c") else Fraction(0)
        for key in keys
    )
    args[4] = WorkerGroups(keys, weights, args[4].sha256)
    streams: list[tuple[Any, Any]] = []
    sizes: list[int] = []

    class BoundaryStream:
        def randrange(self, size: int) -> int:
            sizes.append(size)
            return 9

    def controlled_stream(seed: Any, name: Any) -> Any:
        streams.append((seed, name))
        return (
            BoundaryStream() if name == "nationality" else original_stream(seed, name)
        )

    monkeypatch.setattr(stock, "stream", controlled_stream)
    result = build(tuple(args), tmp_path / "out", "SYN-boundary")
    assert [row["nationality_group"] for row in result.stock] == ["syn_b"]
    assert sizes == [27]
    assert ("SYN-boundary", "nationality") in streams


def test_builder_zip_and_cell_exactness_guards(
    tmp_path: Path, monkeypatch: Any
) -> None:
    args = fixture(tmp_path)
    monkeypatch.setattr(stock, "_allocate", lambda *_args: ((), (0, 0)))
    with pytest.raises(ValueError) as caught:
        build(args, tmp_path / "zip")
    assert type(caught.value) is ValueError

    args = list(fixture(tmp_path / "exact-input"))
    args[1] = pooled_table(tuple(args), (cell("1", "A", "s01_09", 1, 1),))
    args[1] = replace(
        args[1], declared_format=replace(args[1].declared_format, min_employees=0)
    )
    monkeypatch.setattr(stock, "_allocate", lambda *_args: (({},), (0, 0)))
    monkeypatch.setattr(stock, "rounded_median", lambda *_args: Decimal(14))
    refuses("cell_exactness", build, tuple(args), tmp_path / "exact")


def test_builder_salary_minimum_has_exact_refusal(tmp_path: Path) -> None:
    args = list(fixture(tmp_path))
    args[1] = replace(
        args[1], declared_format=replace(args[1].declared_format, min_employees=2)
    )
    refuses("salary_median", build, tuple(args), tmp_path / "out")


def test_write_seam_nested_destination_and_exact_bytes(tmp_path: Path) -> None:
    sidecar: dict[str, Any] = {"tables": {}}
    destination = tmp_path / "missing-parent" / "out"
    record = stock_record(fixture(tmp_path / "inputs")[1])
    _write_seam(destination, (), (), sidecar, input_record=record)
    assert (destination / "december_stock.csv").read_bytes() == (
        b"person_id,registration_number,establishment_id,occupation_group,"
        b"employer_sector,worksite_basis,gender,nationality_group\n"
    )
    refuses(
        "destination_exists",
        _write_seam,
        destination,
        (),
        (),
        {"tables": {}},
        input_record=record,
    )


def test_write_seam_zip_length_check(tmp_path: Path, monkeypatch: Any) -> None:
    record = stock_record(fixture(tmp_path / "inputs")[1])
    tables = dict(stock.TABLES)
    tables["SYN-extra.csv"] = ("person_id",)
    monkeypatch.setattr(stock, "TABLES", tables)
    with pytest.raises(ValueError) as caught:
        _write_seam(tmp_path / "out", (), (), {"tables": {}}, input_record=record)
    assert type(caught.value) is ValueError


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode()


def save_manifest(folder: Path, manifest: dict[str, Any], rehash: bool = True) -> None:
    if rehash:
        manifest.pop("sha256", None)
        manifest["sha256"] = hashlib.sha256(canonical(manifest)).hexdigest()
    (folder / "december.json").write_bytes(canonical(manifest))


def built_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "out"
    build(fixture(tmp_path), folder)
    return folder


def folder_keys(folder: Path) -> dict[str, str]:
    return stock_register_keys(fixture(folder.parent)[0], "SYN")


def folder_record(folder: Path) -> Any:
    """The record under which `built_folder` built: that of the fixture's table."""
    return stock_record(fixture(folder.parent)[1])


def test_seam_members_and_input_refusals(tmp_path: Path) -> None:
    folder = built_folder(tmp_path)
    (folder / "SYN-extra").write_text("invented")
    record = folder_record(folder)
    refuses(
        "seam_members",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=record,
    )
    refuses(
        "seam_input", read_december_stock, tmp_path / "absent", {}, input_record=record
    )


@pytest.mark.parametrize(
    "case,expected",
    [
        ("extra_top", "seam_schema"),
        ("missing_table", "seam_schema"),
        ("missing_continuation", "seam_schema"),
        ("version", "seam_version"),
        ("month", "seam_version"),
        ("streams", "seam_version"),
    ],
)
def test_seam_sidecar_closedness_and_version(
    tmp_path: Path, case: str, expected: str
) -> None:
    folder = built_folder(tmp_path)
    path = folder / "december.json"
    manifest = json.loads(path.read_bytes())
    if case == "extra_top":
        manifest["SYN-extra"] = True
    elif case == "missing_table":
        manifest["tables"].pop("december_stock.csv")
    elif case == "missing_continuation":
        manifest["continuation"].pop("P")
    elif case == "version":
        manifest["version"] = "SYN-other"
    elif case == "month":
        manifest["month"] = "SYN-other"
    else:
        manifest["streams"] = []
    save_manifest(folder, manifest)
    refuses(
        expected,
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )


@pytest.mark.parametrize(
    "case",
    ["extra", "kind", "version", "text", "boolean", "negative"],
)
def test_seam_invalid_continuation(tmp_path: Path, case: str) -> None:
    folder = built_folder(tmp_path)
    manifest = json.loads((folder / "december.json").read_bytes())
    state = manifest["continuation"]["E"]
    if case == "extra":
        state["SYN-extra"] = True
    elif case == "kind":
        state["kind"] = "P"
    elif case == "version":
        state["version"] = "SYN-other"
    elif case == "text":
        state["counter"] = "1"
    elif case == "boolean":
        state["counter"] = True
    else:
        state["counter"] = -1
    save_manifest(folder, manifest)
    refuses(
        "invalid_continuation",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )


def test_seam_zero_continuation_is_valid(tmp_path: Path) -> None:
    folder = built_folder(tmp_path)
    manifest = json.loads((folder / "december.json").read_bytes())
    manifest["continuation"]["E"]["counter"] = 0
    save_manifest(folder, manifest)
    # Hand-worked: the shared fixture places 7 workers.
    read = read_december_stock(
        folder, folder_keys(folder), input_record=folder_record(folder)
    )
    assert len(read.stock) == 7


def test_seam_sidecar_and_table_hash_refusals(tmp_path: Path) -> None:
    folder = built_folder(tmp_path)
    manifest_path = folder / "december.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["month"] = "SYN-other"
    save_manifest(folder, manifest, rehash=False)
    refuses(
        "seam_hash",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )

    folder = built_folder(tmp_path / "second")
    path = folder / "december_stock.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    refuses(
        "seam_hash",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )


def rewrite_table(folder: Path, name: str, rows: list[list[str]]) -> None:
    handle = io.StringIO(newline="")
    csv.writer(handle, lineterminator="\n").writerows(rows)
    (folder / name).write_bytes(handle.getvalue().encode())
    manifest = json.loads((folder / "december.json").read_bytes())
    manifest["tables"][name] = hashlib.sha256((folder / name).read_bytes()).hexdigest()
    save_manifest(folder, manifest)


@pytest.mark.parametrize("case", ["header", "row_shape", "order"])
def test_seam_table_schema_and_order(tmp_path: Path, case: str) -> None:
    folder = built_folder(tmp_path)
    name = "december_stock.csv" if case != "order" else "december_salary_targets.csv"
    rows = list(csv.reader((folder / name).read_text().splitlines()))
    if case == "header":
        rows[0][0] = "SYN-other"
    elif case == "row_shape":
        rows[1].append("SYN-extra")
    else:
        rows = [rows[0], *reversed(rows[1:])]
    rewrite_table(folder, name, rows)
    refuses(
        "seam_order" if case == "order" else "seam_schema",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )


def test_seam_document_schema_and_salary_persons(
    tmp_path: Path, monkeypatch: Any
) -> None:
    folder = built_folder(tmp_path)
    monkeypatch.setattr(stock, "document_errors", lambda *_args: ["SYN-error"])
    refuses(
        "seam_schema",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )
    monkeypatch.undo()

    folder = built_folder(tmp_path / "second")
    name = "december_salary_targets.csv"
    rows = list(csv.reader((folder / name).read_text().splitlines()))
    rows = [rows[0], rows[1]]
    rows[1][0] = "SYN-P-CD8N3PAB"
    rewrite_table(folder, name, rows)
    refuses(
        "salary_persons",
        read_december_stock,
        folder,
        folder_keys(folder),
        input_record=folder_record(folder),
    )


def expand_with_licences(
    args: tuple[Any, ...],
    table: Any,
    cache: Path,
    digest: Any,
    mapping: Any,
) -> Any:
    return _expand_pooled(
        table, replace(args[2], pooled_spread="licences"), cache, digest, mapping
    )


@pytest.mark.parametrize("missing", ["cache", "digest", "mapping"])
def test_pooled_fallback_requires_every_input(tmp_path: Path, missing: str) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 1, 1),))
    cache = tmp_path / "licences.json"
    cache.write_text(json.dumps([licence_row("SYN-code", 1)]))
    values: dict[str, Any] = {
        "cache": cache,
        "digest": hashlib.sha256(cache.read_bytes()).hexdigest(),
        "mapping": {"SYN-code": "A"},
    }
    values[missing] = None
    refuses(
        "missing_pooled_calibration",
        expand_with_licences,
        args,
        table,
        values["cache"],
        values["digest"],
        values["mapping"],
    )


@pytest.mark.parametrize(
    "case",
    [
        "wrong_hash",
        "not_list",
        "row_number",
        "extra_key",
        "nonstring",
        "boolean_count",
        "negative",
        "malformed",
    ],
)
def test_licence_input_refusals(tmp_path: Path, case: str) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 1, 1),))
    cache = tmp_path / "licences.json"
    payload: Any = [licence_row("SYN-code", 1)]
    if case == "not_list":
        payload = {"SYN": "not-a-list"}
    elif case == "row_number":
        payload = [1]
    elif case == "extra_key":
        payload[0]["SYN-extra"] = "SYN"
    elif case == "nonstring":
        payload[0]["lbldy"] = None
    elif case == "boolean_count":
        payload[0]["dd_lrkhs_lnsht"] = True
    elif case == "negative":
        payload[0]["dd_lrkhs_lnsht"] = -1
    cache.write_text("{" if case == "malformed" else json.dumps(payload))
    digest = (
        "0" * 64
        if case == "wrong_hash"
        else hashlib.sha256(cache.read_bytes()).hexdigest()
    )
    refuses(
        "licence_input",
        expand_with_licences,
        args,
        table,
        cache,
        digest,
        {"SYN-code": "A"},
    )


def test_zero_total_pooled_weight_has_exact_refusal(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 1, 1),))
    cache = tmp_path / "licences.json"
    cache.write_text(json.dumps([licence_row("SYN-code", 0)]))
    refuses(
        "missing_pooled_calibration",
        expand_with_licences,
        args,
        table,
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN-code": "A"},
    )


def test_pooled_marker_activity_can_be_a_candidate_section(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    cells = (
        cell("1", "XX*XX", "s01_09", 2, 1),
        cell("1", "*", "s01_09", 2, 2),
    )
    table = replace(pooled_table(args, cells), sections=("XX*XX",))
    refuses(
        "missing_pooled_calibration",
        _expand_pooled,
        table,
        args[2],
        None,
        None,
        None,
    )


def test_named_weights_include_marker_activity(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    cells = (
        cell("1", "XX*XX", "s01_09", 2, 1),
        cell("2", "*", "s01_09", 1, 2),
    )
    table = replace(pooled_table(args, cells), sections=("XX*XX",))
    expanded, sources = _expand_pooled(table, args[2], None, None, None)
    residual = [c for c in expanded.workforce if c.row == 2]
    assert [(c.activity, c.employees) for c in residual] == [("XX*XX", 1)]
    assert sources == {2: "activity_mix"}


def test_named_weights_accumulate_before_residual_spread(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    cells = (
        cell("1", "A", "s01_09", 1, 1),
        cell("2", "A", "s01_09", 2, 2),
        cell("3", "B", "s01_09", 1, 3),
        cell("9", "*", "s01_09", 6, 4),
    )
    expanded, sources = _expand_pooled(
        pooled_table(args, cells), args[2], None, None, None
    )
    residual = [c for c in expanded.workforce if c.row == 4]
    assert {c.activity: c.employees for c in residual} == {"A": 5, "B": 1}
    assert sources == {4: "activity_mix"}


def test_licence_weights_accumulate_across_rows(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 6, 1),))
    table = replace(table, sections=("A", "B"))
    cache = tmp_path / "licences.json"
    rows = [
        licence_row("SYN-a", 1),
        licence_row("SYN-a", 2),
        licence_row("SYN-b", 1),
    ]
    cache.write_text(json.dumps(rows))
    expanded, _sources = expand_with_licences(
        args,
        table,
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN-a": "A", "SYN-b": "B"},
    )
    assert {c.activity: c.employees for c in expanded.workforce} == {"A": 5, "B": 1}


def test_double_pool_ignores_named_cells_when_choosing_preferred_bands(
    tmp_path: Path,
) -> None:
    args = fixture(tmp_path)
    cells = (
        cell("1", "A", "s01_09", 1, 1),
        cell("1", "*", "*", 3, 2),
    )
    table = replace(pooled_table(args, cells), sections=("A", "B"))
    cache = tmp_path / "licences.json"
    cache.write_text(json.dumps([licence_row("SYN-b", 1)]))
    expanded, _sources = expand_with_licences(
        args,
        table,
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN-b": "B"},
    )
    residual = [c for c in expanded.workforce if c.row == 2]
    assert any(c.size_band == "s01_09" for c in residual)


def test_pooled_largest_remainder_precedes_key_ties(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 2, 1),))
    table = replace(table, sections=("A", "B", "C"))
    cache = tmp_path / "licences.json"
    rows = [licence_row("SYN-a", 1), licence_row("SYN-b", 3), licence_row("SYN-c", 2)]
    cache.write_text(json.dumps(rows))
    expanded, _sources = expand_with_licences(
        args,
        table,
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN-a": "A", "SYN-b": "B", "SYN-c": "C"},
    )
    assert {c.activity: c.employees for c in expanded.workforce} == {"B": 1, "C": 1}


def test_equal_remainders_keep_section_then_band_order(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    cells = (
        cell("2", "A", "s10_49", 1, 1),
        cell("2", "B", "s01_09", 1, 2),
        cell("1", "*", "*", 1, 3),
    )
    table = replace(pooled_table(args, cells), sections=("A", "B"))
    expanded, _sources = _expand_pooled(table, args[2], None, None, None)
    residual = [c for c in expanded.workforce if c.row == 3]
    # Hand-worked: named weights (A, s10_49)=1 and (B, s01_09)=1, total 2.
    # Occupation 1 has one pooled worker: exact 1/2 and 1/2, whole 0, residual 1.
    # Equal remainders; key order (section, band) gives (A, s10_49) the extra 1.
    # The turned key (band, section) would give it to (B, s01_09).
    assert {(c.activity, c.size_band, c.employees) for c in residual} == {
        ("A", "s10_49", 1)
    }
