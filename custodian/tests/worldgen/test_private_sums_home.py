"""The raw sums of the private set stand only in the input record.

Decision 0241 item 8. Every file, sum, name and number here is invented. A raw
sum is the SHA-256 of the bytes of the declaration or of one member of the set:
whoever holds one can test a guess of the file against it.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import inspect
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_calibration_shares import calculate as produced_shares
from custodian.tests.test_calibration_shares import case as produced_case
from custodian.tests.test_wages_reference_survivors import inputs_only
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.test_worldgen_stock_survivors_seam import save_manifest
from custodian.tests.test_worldgen_wages_guards import invented_set, pay_parts
from custodian.tests.worldgen.test_employment_gender import invented_gender
from custodian.tests.worldgen.test_pay_register_keys import (
    FUNCTIONS,
    PASSED,
    _call,
    _code,
    _raised,
    _said,
    _tree,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import input_record
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.sealed import valid_hash
from eii_custodian.worldgen.wages import reference
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer

STOCK_SEED = "SYN-sums-stock-c"
PAY_SEED = "SYN-sums-pay-c"
OTHER_BUILD = "SYN-another-build"
ISIC = IsicReference(("A",), {}, {})
COMPANIES = b"activity,area,size_band,companies\nA,national,s01_09,2\n"
WORKFORCE = (
    b"occupation_group,activity,size_band,employees,salary_level_qar\n"
    b"1,A,s01_09,4,3000\n"
)
TABLES, DECLARATION = invented_set()
# The raw sum of each invented file, taken here from its bytes and from no code
# of the world build.
SUMS = {
    "companies": hashlib.sha256(COMPANIES).hexdigest(),
    "workforce": hashlib.sha256(WORKFORCE).hexdigest(),
    "declaration": hashlib.sha256(DECLARATION).hexdigest(),
    **{role: hashlib.sha256(body).hexdigest() for role, body in TABLES.items()},
}
OTHER_SUM = hashlib.sha256(b"an invented file that nobody handed").hexdigest()
GENDER_SUM = hashlib.sha256(b"an invented gender table that nobody draws").hexdigest()
# The raw sum of every role that a record can hold.
EVERY_SUM = {**SUMS, "gender_mix": GENDER_SUM}
ARGUMENTS = (
    "registers",
    "table",
    "parameters",
    "size_mapping",
    "worker_groups",
    "public_lineage",
)
FIRST_SIGNS = 16
DECEMBER_ROLES = ("companies", "workforce", "declaration")
PRIVATE_PARTS = ("declared_format", "pay_format", "calibration", "pay_map")
PAY_SUMS = [
    "employers",
    "fit_spec",
    "manifest",
    "mean_admissions",
    "policy",
    "private_inputs",
    "public_receipts",
    "stock",
    "stock_metadata",
    "targets",
]
# T7: the SHA-256 of the four row files, taken on the code before this change
# from these inputs and these two seeds.
ROWS_BEFORE = {
    "december_coverage.csv": "d5e1698e5de6f6b241ff86d4442b30454a88bd992033aa8a0b0d05d38631a0a6",
    "december_pay_reference.csv": "e7659306a65466f0800af071c232820f10e6c9381c4c77120c729e804e85574e",
    "december_salary_targets.csv": "bf02a8507d173b16db766793cca687138bc4ef493265c27539afbf61ab54bd95",
    "december_stock.csv": "c00a0c37aeb7f5ac7c7e8349f9c8fb7392f3eb2a1db6b5d9976b6db916468523",
}


def _table() -> Any:
    return load_table(COMPANIES, WORKFORCE, DECLARATION, ISIC)


def _record(sums: dict[str, str | None] | None = None, **changes: Any) -> Any:
    """The record of the invented set; `sums` changes or removes single roles."""
    further = {role: SUMS[role] for role in TABLES}
    return stock_record(_table(), {**further, **(sums or {})}, **changes)


def _keyword(function: Callable[..., Any], record: Any) -> dict[str, Any]:
    """The record as the keyword of a function that takes one.

    The code before this change took none. There a case goes on to its own
    assertion and is red at it, instead of stopping at the call; the case of the
    signatures below holds the keyword in place on the code of today.
    """
    if "input_record" in inspect.signature(function).parameters:
        return {"input_record": record}
    return {}


def _december(tmp_path: Path, record: Any, name: str = "stock") -> Any:
    args = list(stock_inputs(tmp_path))
    args[1] = _table()
    return stock.build_december_stock(
        *args,
        seed=STOCK_SEED,
        destination=tmp_path / name,
        **_keyword(stock.build_december_stock, record),
    )


def _month(tmp_path: Path) -> dict[str, str]:
    return stock_register_keys(stock_inputs(tmp_path)[0], STOCK_SEED)


def _reread(tmp_path: Path, record: Any, name: str = "stock") -> Any:
    return stock.read_december_stock(
        tmp_path / name,
        _month(tmp_path),
        **_keyword(stock.read_december_stock, record),
    )


def _pay_inputs(tmp_path: Path, record: Any) -> dict[str, Any]:
    """The pay parts of the present fixture, over a stock of the invented set."""
    inputs = pay_parts()
    built = _december(tmp_path, record)
    declared = _table().declared_format
    further = load_further(
        TABLES,
        declared,
        ISIC,
        inputs["grant"],
        needed_mounts=inputs["needed_mounts"],
        needed_role=inputs["needed_role"],
    )
    places = sorted({row["establishment_id"] for row in built.stock})
    inputs.update(
        stock_folder=tmp_path / "stock",
        register_keys=_month(tmp_path),
        destination=tmp_path / "pay",
        seed=PAY_SEED,
        employers=tuple(Employer(place, "A", "A") for place in places),
        policy=CoveragePolicy(
            True, {"A": False}, {row["person_id"]: False for row in built.stock}
        ),
        further=further,
        declared=declared,
        **_keyword(reference._prepare, record),
    )
    return inputs


def _with_record(inputs: dict[str, Any], record: Any) -> dict[str, Any]:
    kept = {key: value for key, value in inputs.items() if key != "input_record"}
    return {**kept, **_keyword(reference._prepare, record)}


def _held(body: bytes, sums: dict[str, str]) -> list[str]:
    """The roles whose raw sum stands in the bytes, each with the form found."""
    found = []
    for role, digest in sorted(sums.items()):
        forms = {
            "in full": digest,
            "in capitals": digest.upper(),
            "as its first sixteen signs": digest[:FIRST_SIGNS],
            "as its first sixteen signs in capitals": digest[:FIRST_SIGNS].upper(),
        }
        found += [
            f"{role} {form}" for form, text in forms.items() if text.encode() in body
        ]
    return found


def _files(*folders: Path) -> dict[str, bytes]:
    return {
        f"{folder.name}/{path.name}": path.read_bytes()
        for folder in folders
        for path in sorted(folder.iterdir())
    }


def _shown(error: BaseException | None, sums: dict[str, str]) -> list[str]:
    """The roles of which a refusal shows a sum, in any of the forms."""
    return _held(_said(error).encode(), sums)


def _draws(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the streams that the stock opens from here on, in order."""
    names: list[str] = []
    original = stock.stream

    def traced(seed: str, name: str) -> Any:
        names.append(name)
        return original(seed, name)

    monkeypatch.setattr(stock, "stream", traced)
    return names


def _reader() -> Callable[[Any, str], str]:
    reader = getattr(input_record, "calibration_digest", None)
    assert reader is not None, "the record has no reader of a single raw sum"
    return reader


@pytest.mark.parametrize(
    "function",
    [
        stock.build_december_stock,
        stock.read_december_stock,
        reference._prepare,
        stock._write_seam,
    ],
    ids=["build_december_stock", "read_december_stock", "pay_prepare", "write_seam"],
)
def test_each_function_takes_the_record_by_name_and_has_no_default(
    function: Callable[..., Any],
) -> None:
    parameter = inspect.signature(function).parameters.get("input_record")
    assert parameter is not None
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty


@pytest.mark.parametrize(
    "name", ["build_december_stock", "read_december_stock", *FUNCTIONS]
)
def test_each_function_refuses_a_call_without_the_record(
    tmp_path: Path, name: str
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    without = {key: value for key, value in inputs.items() if key != "input_record"}
    if name == "build_december_stock":
        args = list(stock_inputs(tmp_path))
        args[1] = _table()
        second = tmp_path / "second"
        error = _raised(
            stock.build_december_stock, *args, seed=STOCK_SEED, destination=second
        )
        assert type(error) is TypeError
        assert not second.exists()
    elif name == "read_december_stock":
        error = _raised(stock.read_december_stock, tmp_path / "stock", _month(tmp_path))
        assert type(error) is TypeError
    else:
        if name == "read_reference":
            assert _code(_raised(reference.build_reference, **inputs)) == PASSED
        before = _tree(tmp_path)
        assert _code(_call(name, without)) == "WorldRefusal:PAY_INPUT"
        assert _tree(tmp_path) == before


def test_t1_neither_file_holds_the_raw_sum_of_any_role(tmp_path: Path) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    files = _files(inputs["stock_folder"], inputs["destination"])
    assert sorted(files) == [
        "pay/december_coverage.csv",
        "pay/december_pay_reference.csv",
        "pay/pay_reference.json",
        "stock/december.json",
        "stock/december_salary_targets.csv",
        "stock/december_stock.csv",
    ]
    assert sorted(SUMS) == [
        "companies",
        "declaration",
        "nationality_mix",
        "salary_spread",
        "workforce",
    ]
    assert len(set(SUMS.values())) == len(SUMS)
    held = {name: _held(body, SUMS) for name, body in files.items()}
    assert held == {name: [] for name in files}


@pytest.mark.parametrize("role", DECEMBER_ROLES)
def test_t2_a_sum_that_the_record_does_not_hold_refuses_before_any_draw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    drawn = _draws(monkeypatch)
    error = _raised(_december, tmp_path, _record({role: OTHER_SUM}))
    assert _code(error) == "WorldRefusal:digest"
    assert drawn == []
    assert not (tmp_path / "stock").exists()
    assert _shown(error, {**SUMS, "other": OTHER_SUM}) == []


def test_t2_the_same_record_and_table_build_and_draw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    drawn = _draws(monkeypatch)
    assert _code(_raised(_december, tmp_path, _record())) == PASSED
    assert drawn[0] == "dormancy"


@pytest.mark.parametrize("role", [None, *DECEMBER_ROLES])
def test_t2_whoever_holds_the_table_can_make_the_same_comparison(
    tmp_path: Path, role: str | None
) -> None:
    compare = getattr(stock, "check_table_digests", None)
    assert compare is not None, "the holder of the table has no comparison"
    record = _record() if role is None else _record({role: OTHER_SUM})
    error = _raised(compare, _table(), record)
    assert _code(error) == (PASSED if role is None else "WorldRefusal:digest")
    assert _shown(error, {**SUMS, "other": OTHER_SUM}) == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("role", DECEMBER_ROLES)
def test_t2_a_record_without_a_december_member_refuses(
    tmp_path: Path, role: str
) -> None:
    error = _raised(_december, tmp_path, _record({role: None}))
    assert _code(error) == "SealedWorldError:RECORD_BINDING"
    assert not (tmp_path / "stock").exists()


@pytest.mark.parametrize("handed", [None, b"{}", "record"])
def test_t2_another_type_in_the_place_of_the_record_refuses(
    tmp_path: Path, handed: Any
) -> None:
    error = _raised(_december, tmp_path, handed)
    assert _code(error) == "SealedWorldError:RECORD_SHAPE"
    assert not (tmp_path / "stock").exists()
    assert _code(_raised(_december, tmp_path, _record())) == PASSED
    assert _code(_raised(_reread, tmp_path, handed)) == "SealedWorldError:RECORD_SHAPE"


def test_t3_a_december_file_of_another_record_refuses(tmp_path: Path) -> None:
    record = _record()
    _december(tmp_path, record)
    assert _code(_raised(_reread, tmp_path, record)) == PASSED
    # The same six sums, places and commit: only the seed of the build differs.
    other = _record(seed=OTHER_BUILD)
    error = _raised(_reread, tmp_path, other)
    assert _code(error) == "WorldRefusal:seam_record"
    identities = {
        "first": record.build_identity_sha256,
        "other": other.build_identity_sha256,
    }
    assert _shown(error, {**SUMS, **identities}) == []


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("another", "WorldRefusal:seam_record"),
        ("capitals", "WorldRefusal:seam_record"),
        ("bare", "WorldRefusal:seam_record"),
        ("more", "WorldRefusal:seam_record"),
        ("empty", "WorldRefusal:seam_record"),
        ("absent", "WorldRefusal:seam_schema"),
    ],
)
def test_t3_a_changed_identity_refuses_with_its_closing_sum_made_right(
    tmp_path: Path, fault: str, code: str
) -> None:
    record = _record()
    _december(tmp_path, record)
    folder = tmp_path / "stock"
    manifest = json.loads((folder / "december.json").read_bytes())
    right = record.build_identity_sha256
    if fault == "absent":
        manifest.pop("input_record", None)
    else:
        manifest["input_record"] = {
            "another": {
                "build_identity_sha256": _record(seed=OTHER_BUILD).build_identity_sha256
            },
            "capitals": {"build_identity_sha256": right.upper()},
            "bare": right,
            "more": {"build_identity_sha256": right, "SYN-extra": right},
            "empty": {},
        }[fault]
    save_manifest(folder, manifest)
    assert _code(_raised(_reread, tmp_path, record)) == code


def test_t3_the_december_file_names_the_record_by_its_identity(tmp_path: Path) -> None:
    record = _record()
    built = _december(tmp_path, record)
    manifest = json.loads((tmp_path / "stock" / "december.json").read_bytes())
    assert manifest.get("input_record") == {
        "build_identity_sha256": record.build_identity_sha256
    }
    assert dict(built.sidecar["input_record"]) == manifest["input_record"]
    registers = stock_inputs(tmp_path)[0]
    assert set(manifest["input_hashes"]) == {
        *registers.hashes,
        "manifest",
        "size_mapping",
        "worker_groups",
    }


@pytest.mark.parametrize("name", FUNCTIONS)
def test_t4_a_changed_declaration_refuses_as_pay_declared_format(
    tmp_path: Path, name: str
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    if name == "read_reference":
        assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    changed = read_declaration(DECLARATION + b"\n")
    assert changed.sha256 != SUMS["declaration"]
    assert replace(changed, sha256=SUMS["declaration"]) == inputs["declared"]
    before = _tree(tmp_path)
    error = _call(name, {**inputs, "declared": changed})
    assert _code(error) == "WorldRefusal:PAY_DECLARED_FORMAT"
    assert _tree(tmp_path) == before
    assert _shown(error, {**SUMS, "changed": changed.sha256}) == []


def _named(tmp_path: Path, record: Any) -> None:
    """Let the December file name another record, with its closing sum made right."""
    folder = tmp_path / "stock"
    manifest = json.loads((folder / "december.json").read_bytes())
    manifest["input_record"] = {"build_identity_sha256": record.build_identity_sha256}
    save_manifest(folder, manifest)


def _faulty(tmp_path: Path, name: str, record: Any) -> dict[str, Any]:
    """The pay inputs under a record with one fault, each function at its own start.

    The builder starts from a December file of that record and from no pay folder.
    The reader starts from a pay folder that passed under the rightful record;
    then the December file names the record with the fault and nothing else moves.
    """
    if name == "build_reference":
        return _pay_inputs(tmp_path, record)
    inputs = _pay_inputs(tmp_path, _record())
    assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    assert _code(_call(name, inputs)) == PASSED
    _named(tmp_path, record)
    return _with_record(inputs, record)


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("side", ["table", "record"])
def test_t4_a_changed_sum_of_the_salary_table_refuses_as_a_changed_input(
    tmp_path: Path, name: str, side: str
) -> None:
    # Either the handed table has another raw sum than the record holds, or the
    # record of the whole build holds another one than the table has.
    if side == "record":
        inputs = _faulty(tmp_path, name, _record({"salary_spread": OTHER_SUM}))
    else:
        inputs = _pay_inputs(tmp_path, _record())
        if name == "read_reference":
            assert _code(_raised(reference.build_reference, **inputs)) == PASSED
        salary = replace(inputs["further"].salary, sha256=OTHER_SUM)
        inputs["further"] = replace(inputs["further"], salary=salary)
    assert inputs["destination"].exists() == (name == "read_reference")
    before = _tree(tmp_path)
    error = _call(name, inputs)
    assert _code(error) == "WorldRefusal:PAY_INPUT_HASH"
    assert _tree(tmp_path) == before
    assert _shown(error, {**SUMS, "other": OTHER_SUM}) == []
    # The comparison with the record refuses by itself: it reads no pay folder.
    alone = _raised(reference._prepare, **inputs_only(inputs))
    assert _code(alone) == "WorldRefusal:PAY_INPUT_HASH"


@pytest.mark.parametrize("name", FUNCTIONS)
def test_t4_a_pay_call_under_another_record_refuses_at_the_december_reader(
    tmp_path: Path, name: str
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    if name == "read_reference":
        assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    other = _with_record(inputs, _record(seed=OTHER_BUILD))
    assert _code(_call(name, other)) == "WorldRefusal:seam_record"


@pytest.mark.parametrize("name", FUNCTIONS)
def test_t4_a_record_without_the_salary_table_refuses(
    tmp_path: Path, name: str
) -> None:
    inputs = _faulty(tmp_path, name, _record({"salary_spread": None}))
    assert inputs["destination"].exists() == (name == "read_reference")
    before = _tree(tmp_path)
    assert _code(_call(name, inputs)) == "SealedWorldError:RECORD_BINDING"
    assert _tree(tmp_path) == before


def test_t5_the_pay_file_holds_one_sum_in_the_place_of_the_private_parts(
    tmp_path: Path,
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    metadata = json.loads((inputs["destination"] / "pay_reference.json").read_bytes())
    assert sorted(metadata["input_hashes"]) == PAY_SUMS
    assert all(valid_hash(value) for value in metadata["input_hashes"].values())
    assert [part for part in PRIVATE_PARTS if part in metadata["input_hashes"]] == []


def _changed(inputs: dict[str, Any], part: str) -> dict[str, Any]:
    """One private part with other content; no raw sum and no other part moves."""
    if part == "declared_format":
        declared = inputs["declared"]
        return {"declared": replace(declared, min_companies=declared.min_companies + 1)}
    if part == "pay_format":
        return {"pay_format": replace(inputs["pay_format"], quantum=Decimal("0.1"))}
    if part == "pay_map":
        return {"pay_map": PayMap(True, {"A": "A"}, frozenset({"A", "B"}))}
    salary = inputs["further"].salary
    rows = tuple(
        {**row, "pay": "3500"} if row["pct"] == "p90" else row for row in salary.rows
    )
    return {"further": replace(inputs["further"], salary=replace(salary, rows=rows))}


@pytest.mark.parametrize("part", PRIVATE_PARTS)
def test_t5_each_private_part_changed_by_itself_refuses_as_pay_input_hash(
    tmp_path: Path, part: str
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    metadata = json.loads((inputs["destination"] / "pay_reference.json").read_bytes())
    changed = {**inputs, **_changed(inputs, part)}
    fresh = reference._prepare(**inputs_only(changed)).hashes
    held = metadata["input_hashes"]
    assert sorted(fresh) == sorted(held)
    assert [name for name in sorted(held) if fresh[name] != held[name]] == [
        "private_inputs"
    ]
    before = _tree(tmp_path)
    error = _call("read_reference", changed)
    assert _code(error) == "WorldRefusal:PAY_INPUT_HASH"
    assert _tree(tmp_path) == before


def test_t5_the_one_sum_stands_over_the_identity_and_the_four_parts_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = _record()
    inputs = _pay_inputs(tmp_path, record)
    taken: list[tuple[Any, str]] = []
    digest = reference._digest

    def spy(value: Any) -> str:
        taken.append((value, digest(value)))
        return taken[-1][1]

    monkeypatch.setattr(reference, "_digest", spy)
    hashes = reference._prepare(**inputs_only(inputs)).hashes
    salary = inputs["further"].salary
    parts = {
        "declared_format": [s for v, s in taken if v is inputs["declared"]],
        "pay_format": [s for v, s in taken if v is inputs["pay_format"]],
        "calibration": [
            s
            for v, s in taken
            if isinstance(v, dict) and v.get("sha256") == salary.sha256
        ],
        "pay_map": [s for v, s in taken if v is inputs["pay_map"]],
    }
    assert sorted(parts) == sorted(PRIVATE_PARTS)
    assert [name for name, sums in parts.items() if len(sums) != 1] == []
    over = {name: sums[0] for name, sums in parts.items()}
    over["input_record"] = record.build_identity_sha256
    assert hashes.get("private_inputs") == digest(over)


def test_t10_the_one_sum_belongs_to_its_build(tmp_path: Path) -> None:
    # Two builds from the same declaration, tables, format and map, under two
    # records that differ in the seed of the build alone.
    held = []
    for number, seed in enumerate(("SYN-first-build", OTHER_BUILD)):
        folder = tmp_path / f"build-{number}"
        folder.mkdir()
        inputs = _pay_inputs(folder, _record(seed=seed))
        assert _code(_raised(reference.build_reference, **inputs)) == PASSED
        path = inputs["destination"] / "pay_reference.json"
        held.append(json.loads(path.read_bytes())["input_hashes"])
    first, second = (sums.get("private_inputs") for sums in held)
    assert valid_hash(first) and valid_hash(second)
    assert first != second


def test_t6_the_reader_gives_the_raw_sum_of_each_role() -> None:
    record = _record({"gender_mix": OTHER_SUM})
    roles = sorted(input_record.CALIBRATION_ROLES)
    assert roles == sorted([*SUMS, "gender_mix"])
    assert {role: _reader()(record, role) for role in roles} == {
        **SUMS,
        "gender_mix": OTHER_SUM,
    }


@pytest.mark.parametrize(
    ("handed", "role", "code"),
    [
        ("bytes", "declaration", "RECORD_SHAPE"),
        ("none", "declaration", "RECORD_SHAPE"),
        ("text", "declaration", "RECORD_SHAPE"),
        ("record", "seed", "RECORD_SHAPE"),
        ("record", "Declaration", "RECORD_SHAPE"),
        ("record", "", "RECORD_SHAPE"),
        ("record", None, "RECORD_SHAPE"),
        ("record", ("declaration",), "RECORD_SHAPE"),
        ("record", "gender_mix", "RECORD_BINDING"),
    ],
)
def test_t6_another_type_an_unknown_role_and_an_absent_member_refuse(
    handed: str, role: Any, code: str
) -> None:
    record = _record()
    value = {
        "bytes": input_record.to_bytes(record),
        "none": None,
        "text": "record",
        "record": record,
    }[handed]
    reader = _reader()
    error = _raised(reader, value, role)
    assert _code(error) == "SealedWorldError:" + code
    assert _shown(error, SUMS) == []
    assert error is not None
    assert error.__cause__ is None and error.__context__ is None


def test_t6_no_text_form_of_the_record_shows_a_sum() -> None:
    record = _record()
    assert _reader()(record, "declaration") == SUMS["declaration"]
    texts = "\n".join([str(record), repr(record), f"{record}", f"{record!r:>4}"])
    assert texts.count("UnsignedInputRecord()") == len(texts.splitlines())
    identity = {"identity": record.build_identity_sha256}
    assert _held(texts.encode(), {**SUMS, **identity}) == []


HEX_SUM = st.text("0123456789abcdef", min_size=64, max_size=64)


@settings(deadline=None)
@given(
    st.fixed_dictionaries(
        {
            role: st.one_of(st.none(), HEX_SUM)
            for role in sorted(input_record.CALIBRATION_ROLES)
        }
    )
)
def test_t6_any_record_gives_back_each_sum_that_it_holds(
    sums: dict[str, str | None],
) -> None:
    reader = _reader()
    record = _record(sums)
    for role, handed in sums.items():
        if handed is None:
            error = _raised(reader, record, role)
            assert _code(error) == "SealedWorldError:RECORD_BINDING"
        else:
            assert reader(record, role) == handed
    held = {role: handed for role, handed in sums.items() if handed is not None}
    assert _held((str(record) + repr(record)).encode(), held) == []


def test_t7_the_rows_keep_their_bytes_and_pay_leaves_december_alone(
    tmp_path: Path,
) -> None:
    inputs = _pay_inputs(tmp_path, _record())
    before = _tree(inputs["stock_folder"])
    assert [_code(_call(name, inputs)) for name in FUNCTIONS] == [PASSED, PASSED]
    assert _tree(inputs["stock_folder"]) == before
    rows = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for folder in (inputs["stock_folder"], inputs["destination"])
        for path in sorted(folder.glob("*.csv"))
    }
    assert rows == ROWS_BEFORE


def test_t8_the_gender_part_of_a_drawn_december_holds_no_sum(tmp_path: Path) -> None:
    state, declaration = invented_gender(tmp_path / "gender")
    args = stock_inputs(tmp_path)
    table_sum = state.table.sha256
    assert valid_hash(table_sum) and state.chain[0].sha256 == table_sum
    record = stock_record(args[1], {"gender_mix": table_sum})
    drawn: dict[str, Any] = {"gender": state, "gender_declaration": declaration}
    error = _raised(
        stock.build_december_stock,
        *args,
        seed=STOCK_SEED,
        destination=tmp_path / "drawn",
        **drawn,
        **_keyword(stock.build_december_stock, record),
    )
    assert _code(error) == PASSED
    body = (tmp_path / "drawn" / "december.json").read_bytes()
    part = json.loads(body)["gender"]
    assert part == {"status": "drawn", "method": "employment.gender", "version": "1"}
    assert re.findall(r"[0-9A-Fa-f]{16,}", json.dumps(part)) == []
    assert _held(body, {"gender_mix": table_sum}) == []
    rows = (tmp_path / "drawn" / "december_stock.csv").read_text().splitlines()[1:]
    assert rows and {row.split(",")[6] for row in rows} <= set(declaration.codes)


def _handed(tmp_path: Path, **changed: Any) -> list[Any]:
    """The six arguments of the December writer, single ones replaced by name."""
    assert set(changed) <= set(ARGUMENTS)
    args = dict(zip(ARGUMENTS, stock_inputs(tmp_path), strict=True))
    return list({**args, "table": _table(), **changed}.values())


def _write(
    tmp_path: Path, record: Any, args: list[Any], name: str = "stock", **more: Any
) -> Any:
    return stock.build_december_stock(
        *args,
        seed=STOCK_SEED,
        destination=tmp_path / name,
        input_record=record,
        **more,
    )


def test_every_role_of_a_record_has_an_invented_sum_of_its_own() -> None:
    assert set(EVERY_SUM) == set(input_record.CALIBRATION_ROLES)
    assert len(set(EVERY_SUM.values())) == len(EVERY_SUM)
    assert all(valid_hash(value) for value in EVERY_SUM.values())
    assert OTHER_SUM not in EVERY_SUM.values()


def test_the_record_names_the_members_that_it_holds() -> None:
    names = getattr(input_record, "present_roles", None)
    assert names is not None, "the record cannot name the members that it holds"
    assert names(_record({"gender_mix": GENDER_SUM})) == tuple(sorted(EVERY_SUM))
    assert names(_record()) == tuple(sorted(SUMS))
    fewer = _record({"companies": None, "salary_spread": None})
    assert names(fewer) == ("declaration", "nationality_mix", "workforce")
    assert _code(_raised(names, b"{}")) == "SealedWorldError:RECORD_SHAPE"
    assert not any(valid_hash(text) for text in names(_record()))


@pytest.mark.parametrize("role", sorted(EVERY_SUM))
def test_u1_the_raw_sum_of_a_role_as_the_sum_of_the_worker_groups_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, role: str
) -> None:
    record = _record({"gender_mix": GENDER_SUM})
    groups = replace(stock_inputs(tmp_path)[4], sha256=EVERY_SUM[role])
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, _handed(tmp_path, worker_groups=groups))
    assert _code(error) == "WorldRefusal:private_sum"
    assert drawn == []
    assert not (tmp_path / "stock").exists()
    assert _shown(error, EVERY_SUM) == []
    # Right in all else: with the sum of the fixture the same call builds.
    assert _code(_raised(_write, tmp_path, record, _handed(tmp_path))) == PASSED
    assert drawn[0] == "dormancy"


def _placed(tmp_path: Path, place: str, text: str) -> dict[str, Any]:
    """One text laid into one place that the writer copies into its file."""
    registers, _, parameters, _, groups, lineage = stock_inputs(tmp_path)
    entry = dict(lineage["frame"])
    further = {**registers.hashes, "SYN-further": text}
    named = {**registers.hashes, text: OTHER_SUM}
    counted = {**registers.counts, text: 0}
    return {
        "worker_groups": {"worker_groups": replace(groups, sha256=text)},
        "manifest_sum": {"parameters": replace(parameters, sha256=text)},
        "register_sum": {"registers": replace(registers, hashes=further)},
        "register_name": {"registers": replace(registers, hashes=named)},
        "count_name": {"registers": replace(registers, counts=counted)},
        "lineage_sum": {
            "public_lineage": {**lineage, "SYN-further": {**entry, "sha256": text}}
        },
        "lineage_text": {
            "public_lineage": {**lineage, "SYN-further": {**entry, "dataset": text}}
        },
        "lineage_list": {
            "public_lineage": {**lineage, "SYN-further": {**entry, "parts": [text]}}
        },
        "lineage_name": {"public_lineage": {**lineage, text: entry}},
    }[place]


FORMS: dict[str, Callable[[str], str]] = {
    "small": str,
    "capitals": str.upper,
    "inside": "SYN-sum:{}".format,
}
COPIED = [
    ("register_sum", "companies", "small"),
    ("lineage_sum", "workforce", "small"),
    ("lineage_sum", "declaration", "capitals"),
    ("register_sum", "salary_spread", "capitals"),
    ("manifest_sum", "nationality_mix", "small"),
    ("worker_groups", "declaration", "capitals"),
    ("worker_groups", "companies", "inside"),
    ("lineage_text", "gender_mix", "inside"),
    ("lineage_list", "workforce", "capitals"),
    ("lineage_name", "workforce", "small"),
    ("register_name", "declaration", "small"),
    ("count_name", "companies", "small"),
]


@pytest.mark.parametrize(("place", "role", "form"), COPIED)
def test_u2_a_private_sum_in_any_copied_place_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str, role: str, form: str
) -> None:
    record = _record({"gender_mix": GENDER_SUM})
    text = FORMS[form](EVERY_SUM[role])
    assert EVERY_SUM[role] in text.lower()
    args = _handed(tmp_path, **_placed(tmp_path, place, text))
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, args)
    assert _code(error) == "WorldRefusal:private_sum"
    assert drawn == []
    assert not (tmp_path / "stock").exists()
    assert _shown(error, EVERY_SUM) == []


@pytest.mark.parametrize("place", sorted({place for place, _, _ in COPIED}))
def test_u2_a_sum_that_the_record_does_not_hold_is_copied_as_before(
    tmp_path: Path, place: str
) -> None:
    # The counter-case of each place: the same text of another file passes, and
    # so does the sum of a role that this record does not hold.
    for number, text in enumerate((OTHER_SUM, GENDER_SUM.upper())):
        args = _handed(tmp_path, **_placed(tmp_path, place, text))
        name = f"stock-{number}"
        assert _code(_raised(_write, tmp_path, _record(), args, name)) == PASSED
        assert text.encode() in (tmp_path / name / "december.json").read_bytes()


PLAIN = st.one_of(st.none(), st.integers(), st.text("ghijkl -_:", max_size=8))
# Each raw sum in each of the letter forms, as a member or as a name.
SUM_TEXTS = st.sampled_from(
    [form(digest) for digest in sorted(EVERY_SUM.values()) for form in FORMS.values()]
)


def _nested(
    leaves: st.SearchStrategy[Any], sums: st.SearchStrategy[str] = SUM_TEXTS
) -> st.SearchStrategy[Any]:
    """Lists, tuples and mappings of the leaves, the names of a mapping included."""
    names = st.one_of(st.text("ghijkl", max_size=4), sums)
    return st.recursive(
        leaves,
        lambda inner: st.one_of(
            st.lists(inner, max_size=3),
            st.lists(inner, max_size=3).map(tuple),
            st.dictionaries(names, inner, max_size=3),
        ),
        max_leaves=8,
    )


@settings(deadline=None)
@given(
    held=st.frozensets(st.sampled_from(sorted(EVERY_SUM))),
    value=_nested(st.one_of(PLAIN, SUM_TEXTS)),
)
def test_u2_a_copied_value_refuses_exactly_when_its_written_form_holds_a_sum(
    held: frozenset[str], value: Any
) -> None:
    compare = getattr(stock, "check_copied_sums", None)
    assert compare is not None, "the writer has no comparison of what it copies"
    record = _record(
        {role: EVERY_SUM[role] if role in held else None for role in EVERY_SUM}
    )
    # What a file would hold of the value: its JSON text, in small letters.
    written = json.dumps(value).lower()
    hit = any(EVERY_SUM[role] in written for role in held)
    error = _raised(compare, record, value)
    assert _code(error) == ("WorldRefusal:private_sum" if hit else PASSED)
    assert _shown(error, EVERY_SUM) == []


def _produced(**changed: str) -> Any:
    """The worker groups of the normal producer over the invented private parts."""
    parts = {"declaration": SUMS["declaration"], "mix": SUMS["nationality_mix"]}
    parts.update(changed)
    confirmed, mix = produced_case()
    confirmed = replace(
        confirmed, declaration_sha256=parts["declaration"], mix_sha256=parts["mix"]
    )
    mix = replace(mix, sha256=parts["mix"])
    return produced_shares(confirmed=confirmed, mix=mix)[0].groups


def test_u3_the_worker_groups_of_the_normal_producer_pass_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    groups = _produced()
    # One sum over several parts, two raw sums of the private set among them.
    assert valid_hash(groups.sha256) and groups.sha256 not in EVERY_SUM.values()
    assert _produced(declaration=OTHER_SUM).sha256 != groups.sha256
    assert _produced(mix=OTHER_SUM).sha256 != groups.sha256
    record = _record({"gender_mix": GENDER_SUM})
    drawn = _draws(monkeypatch)
    args = _handed(tmp_path, worker_groups=groups)
    assert _code(_raised(_write, tmp_path, record, args)) == PASSED
    assert drawn[0] == "dormancy"
    body = (tmp_path / "stock" / "december.json").read_bytes()
    assert json.loads(body)["input_hashes"]["worker_groups"] == groups.sha256
    assert _held(body, EVERY_SUM) == []
    assert _code(_raised(_reread, tmp_path, record)) == PASSED


def _drawn(tmp_path: Path) -> tuple[list[Any], dict[str, Any], str]:
    """The arguments of a drawn gender, with the raw sum of its invented table."""
    state, declaration = invented_gender(tmp_path / "gender")
    table_sum = state.table.sha256
    assert valid_hash(table_sum) and table_sum != OTHER_SUM
    more = {"gender": state, "gender_declaration": declaration}
    return list(stock_inputs(tmp_path)), more, table_sum


@pytest.mark.parametrize(
    ("held", "code"),
    [(None, "SealedWorldError:RECORD_BINDING"), (OTHER_SUM, "WorldRefusal:digest")],
    ids=["absent", "another"],
)
def test_u4_a_drawn_gender_asks_the_record_for_the_sum_of_its_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, held: str | None, code: str
) -> None:
    args, more, table_sum = _drawn(tmp_path)
    record = stock_record(args[1], {"gender_mix": held})
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, args, "drawn", **more)
    assert _code(error) == code
    assert drawn == []
    assert not (tmp_path / "drawn").exists()
    assert _shown(error, {"gender_mix": table_sum, "other": OTHER_SUM}) == []
    # The one fault is in the record: with the sum of its table the call builds.
    right = stock_record(args[1], {"gender_mix": table_sum})
    assert _code(_raised(_write, tmp_path, right, args, "drawn", **more)) == PASSED
    assert drawn[0] == "dormancy"


@pytest.mark.parametrize("role", DECEMBER_ROLES)
def test_u5_a_december_file_under_a_record_without_a_member_refuses(
    tmp_path: Path, role: str
) -> None:
    record = _record()
    _december(tmp_path, record)
    assert _code(_raised(_reread, tmp_path, record)) == PASSED
    # The identity and the closing sum are made right for the record that lacks.
    lacking = _record({role: None})
    _named(tmp_path, lacking)
    before = _tree(tmp_path)
    error = _raised(_reread, tmp_path, lacking)
    assert _code(error) == "SealedWorldError:RECORD_BINDING"
    assert _tree(tmp_path) == before
    # Made right for the whole record again, the same bytes pass.
    _named(tmp_path, record)
    assert _code(_raised(_reread, tmp_path, record)) == PASSED


def test_u5_a_drawn_december_file_under_a_record_without_the_gender_table_refuses(
    tmp_path: Path,
) -> None:
    args, more, table_sum = _drawn(tmp_path)
    record = stock_record(args[1], {"gender_mix": table_sum})
    assert _code(_raised(_write, tmp_path, record, args, **more)) == PASSED
    declaration = more["gender_declaration"]

    def reread(under: Any) -> BaseException | None:
        return _raised(
            stock.read_december_stock,
            tmp_path / "stock",
            stock_register_keys(args[0], STOCK_SEED),
            input_record=under,
            gender_declaration=declaration,
        )

    assert _code(reread(record)) == PASSED
    assert json.loads((tmp_path / "stock" / "december.json").read_bytes())[
        "gender"
    ] == {"status": "drawn", "method": "employment.gender", "version": "1"}
    lacking = stock_record(args[1])
    _named(tmp_path, lacking)
    before = _tree(tmp_path)
    assert _code(reread(lacking)) == "SealedWorldError:RECORD_BINDING"
    assert _tree(tmp_path) == before
    _named(tmp_path, record)
    assert _code(reread(record)) == PASSED


@pytest.mark.parametrize(
    "member",
    ["drawn", ["drawn"], None, {"status": "DRAWN"}, {"status": ["drawn"]}, {}],
    ids=["bare", "list", "null", "capitals", "nested", "empty"],
)
def test_u5_a_gender_member_of_another_shape_refuses_as_before(
    tmp_path: Path, member: Any
) -> None:
    record = _record()
    _december(tmp_path, record)
    folder = tmp_path / "stock"
    manifest = json.loads((folder / "december.json").read_bytes())
    manifest["gender"] = member
    save_manifest(folder, manifest)
    assert _code(_raised(_reread, tmp_path, record)) == "WorldRefusal:seam_schema"


def test_u6_a_december_without_drawn_gender_asks_for_no_gender_table(
    tmp_path: Path,
) -> None:
    record = _record()
    absent = _raised(_reader(), record, "gender_mix")
    assert _code(absent) == "SealedWorldError:RECORD_BINDING"
    assert _code(_raised(_december, tmp_path, record)) == PASSED
    manifest = json.loads((tmp_path / "stock" / "december.json").read_bytes())
    assert manifest["gender"]["status"] == "not_drawn"
    assert _code(_raised(_reread, tmp_path, record)) == PASSED


# The sums of the stock fixture are one letter each: sixty-four times a for its
# declaration, b for its companies and c for its workforce.
LETTER_SUMS = {"declaration": "a" * 64, "companies": "b" * 64, "workforce": "c" * 64}
# V1: a text that holds no sum, and whose form in `december.json` holds one. The
# sign U+AAAA is written as a backslash, u and four letters a; a backspace as a
# backslash and the letter b; half of a pair of signs, U+DAAA, as a backslash,
# u, d and three letters a.
WRITTEN_ONLY = {
    "four_signs": ("declaration", "\uaaaa" + "a" * 60),
    "backspace": ("companies", "\b" + "b" * 63),
    "half_pair": ("declaration", "\udaaa" + "a" * 61),
}
# V6: the same texts one letter short; their written form holds no sum.
WRITTEN_SHORT = {
    "four_signs": ("declaration", "\uaaaa" + "a" * 59),
    "backspace": ("companies", "\b" + "b" * 62),
    "half_pair": ("declaration", "\udaaa" + "a" * 60),
}


def _fixture_case(tmp_path: Path, place: str, text: str) -> tuple[Any, list[Any]]:
    """The record of the stock fixture and its call with one text in one place."""
    table = stock_inputs(tmp_path)[1]
    record = stock_record(table)
    assert {
        role: input_record.calibration_digest(record, role) for role in LETTER_SUMS
    } == LETTER_SUMS
    return record, _handed(tmp_path, table=table, **_placed(tmp_path, place, text))


@pytest.mark.parametrize("place", ["lineage_text", "lineage_name"])
@pytest.mark.parametrize("escape", sorted(WRITTEN_ONLY))
def test_v1_a_sum_that_only_the_written_form_of_a_text_holds_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, escape: str, place: str
) -> None:
    role, text = WRITTEN_ONLY[escape]
    # The text holds no sum; what the file would hold of it does.
    assert LETTER_SUMS[role] not in text.lower()
    assert LETTER_SUMS[role] in json.dumps(text).lower()
    record, args = _fixture_case(tmp_path, place, text)
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, args)
    assert _code(error) == "WorldRefusal:private_sum"
    assert drawn == []
    assert not (tmp_path / "stock").exists()
    assert _shown(error, LETTER_SUMS) == []


# V2: the sums of a record whose written escapes are known: the backspace and
# the form feed are written with the letters b and f.
WRITTEN_SUMS = {**EVERY_SUM, "companies": "b" * 64, "workforce": "f" * 64}


def _escaped(digest: str) -> list[str]:
    """Texts whose escape, with what follows, makes the sum or misses it by one."""
    texts = ["\b" + digest[1:], "\f" + digest[1:]]
    # A sign beyond the first plane is written as two escapes of four signs.
    texts.append(chr(0x10000 + int(digest[:2], 16)) + digest[2:])
    for signs in (1, 2, 3, 4):
        lead = chr(int(("ffff" + digest[:signs])[-4:], 16))
        rest = digest[signs:]
        texts += [lead + rest, lead + rest.upper(), lead + rest[:-1]]
    return texts


WRITTEN_TEXTS = st.sampled_from(
    [
        text
        for digest in sorted(WRITTEN_SUMS.values())
        for text in [*(form(digest) for form in FORMS.values()), *_escaped(digest)]
    ]
)


def _leaves(value: Any) -> list[str]:
    """Every text of a value, the names included: the walk of this test alone."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        pairs = [member for pair in value.items() for member in pair]
        return [text for member in pairs for text in _leaves(member)]
    if isinstance(value, (list, tuple)):
        return [text for member in value for text in _leaves(member)]
    return []


@settings(deadline=None)
@given(
    held=st.frozensets(st.sampled_from(sorted(WRITTEN_SUMS))),
    value=_nested(st.one_of(PLAIN, WRITTEN_TEXTS), WRITTEN_TEXTS),
)
@example(held=frozenset(WRITTEN_SUMS), value={"SYN-member": ["\b" + "b" * 63]})
@example(held=frozenset(WRITTEN_SUMS), value={"\f" + "f" * 63: None})
@example(held=frozenset(WRITTEN_SUMS), value=("\uffff" + "f" * 60,))
@example(held=frozenset(WRITTEN_SUMS), value=["\uffff" + "F" * 60])
def test_v2_a_copied_value_refuses_exactly_when_its_written_form_holds_a_sum(
    held: frozenset[str], value: Any
) -> None:
    record = _record(
        {role: WRITTEN_SUMS[role] if role in held else None for role in WRITTEN_SUMS}
    )
    # What a file would hold of the value: its JSON text, in small letters.
    written = json.dumps(value).lower()
    hit = any(WRITTEN_SUMS[role] in written for role in held)
    itself = any(
        WRITTEN_SUMS[role] in text.lower() for role in held for text in _leaves(value)
    )
    # A text that holds a sum holds it in its written form too.
    assert hit or not itself
    error = _raised(stock.check_copied_sums, record, value)
    assert _code(error) == ("WorldRefusal:private_sum" if hit else PASSED)
    assert _shown(error, WRITTEN_SUMS) == []


# A sum of digits alone, for the one row member that is a number.
DIGIT_SUM = "7" * 64
OTHER_DIGITS = "8" * 64
ROW_PLACES = (
    "registration",
    "gender_code",
    "occupation_group",
    "activity",
    "size_band",
    "salary_level",
)
# An older guard refuses every such value by itself, after the first draw and
# before any folder: no size class has such a band, and no median has so many
# digits. The comparison of the sums stands before both and before the draw.
OLDER_GUARDS = {
    "size_band": "WorldRefusal:uncovered_size_class",
    "salary_level": "WorldRefusal:salary_median",
}


# The places whose value reaches a row file in the invented call; the two of
# `OLDER_GUARDS` never do.
REACH_A_FILE = (
    "worker_group",
    "registration",
    "gender_code",
    "occupation_group",
    "activity",
)


def _row_record(tmp_path: Path, place: str) -> tuple[Any, str]:
    """The record of the call of one place, and one private sum that it holds."""
    if place == "gender_code":
        args, _, table_sum = _drawn(tmp_path)
        return stock_record(args[1], {"gender_mix": table_sum}), table_sum
    record = _record({"gender_mix": GENDER_SUM, "salary_spread": DIGIT_SUM})
    return record, DIGIT_SUM if place == "salary_level" else GENDER_SUM


def _row_args(
    tmp_path: Path, place: str, text: str
) -> tuple[list[Any], dict[str, Any]]:
    """A call with one text in one handed place that becomes a member of a row."""
    if place == "gender_code":
        args, more, _ = _drawn(tmp_path)
        declaration = more["gender_declaration"]
        swap = {declaration.codes[0]: text}
        more["gender_declaration"] = replace(
            declaration,
            codes=tuple(swap.get(code, code) for code in declaration.codes),
            category_codes=tuple(
                (category, swap.get(code, code))
                for category, code in declaration.category_codes
            ),
        )
        return args, more
    registers, _, _, _, groups, _ = stock_inputs(tmp_path)
    table = _table()
    (cell,) = table.workforce
    changed: dict[str, Any]
    if place == "worker_group":
        only = replace(groups, keys=(text,), weights=(Fraction(1),))
        changed = {"worker_groups": only}
    elif place == "registration":
        # The first company that can be chosen has the text as its whole key;
        # each further one holds it too, so whichever employs carries it.
        keys = iter(
            [text, *(f"{text}-{number}" for number in range(len(registers.rows)))]
        )
        rows = tuple(
            replace(row, key=next(keys))
            if row.eligible and row.source == "biz_register"
            else row
            for row in registers.rows
        )
        changed = {"registers": replace(registers, rows=rows)}
    elif place == "activity":
        # Right in all else: the companies of the activity carry the same text.
        rows = tuple(
            replace(row, section=text) if row.section == cell.activity else row
            for row in registers.rows
        )
        changed = {
            "registers": replace(registers, rows=rows),
            "table": replace(table, workforce=(replace(cell, activity=text),)),
        }
    else:
        member: dict[str, Any] = (
            {"salary_level_qar": Decimal(text)}
            if place == "salary_level"
            else {{"occupation_group": place, "size_band": place}[place]: text}
        )
        changed = {"table": replace(table, workforce=(replace(cell, **member),))}
    return _handed(tmp_path, **changed), {}


def _refuses_before_any_draw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str, form: str
) -> None:
    record, digest = _row_record(tmp_path, place)
    args, more = _row_args(tmp_path, place, FORMS[form](digest))
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, args, **more)
    assert _code(error) == "WorldRefusal:private_sum"
    assert drawn == []
    assert not (tmp_path / "stock").exists()
    assert _shown(error, {**EVERY_SUM, "of the place": digest}) == []


@pytest.mark.parametrize("form", sorted(FORMS))
def test_v3_a_private_sum_as_the_only_key_of_the_worker_groups_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    # One key of weight one, and the lawful sum of the fixture over the groups.
    _refuses_before_any_draw(tmp_path, monkeypatch, "worker_group", form)


@pytest.mark.parametrize("place", ROW_PLACES)
def test_v4_a_private_sum_in_a_handed_value_that_becomes_a_row_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    _refuses_before_any_draw(tmp_path, monkeypatch, place, "small")


@pytest.mark.parametrize("place", ["worker_group", *ROW_PLACES])
def test_v6_the_same_call_with_a_value_that_is_no_private_sum_goes_on_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    record, digest = _row_record(tmp_path, place)
    text = OTHER_DIGITS if place == "salary_level" else OTHER_SUM
    assert text != digest and text not in EVERY_SUM.values()
    args, more = _row_args(tmp_path, place, text)
    drawn = _draws(monkeypatch)
    error = _raised(_write, tmp_path, record, args, **more)
    # It builds, or the older guard of the place refuses it after the first draw.
    assert _code(error) == OLDER_GUARDS.get(place, PASSED)
    assert drawn[0] == "dormancy"
    assert (tmp_path / "stock").exists() == (place not in OLDER_GUARDS)
    if place in REACH_A_FILE and place != "gender_code":
        held = b"".join(_files(tmp_path / "stock").values())
        assert text.encode() in held


@pytest.mark.parametrize("place", ["lineage_text", "lineage_name"])
@pytest.mark.parametrize("escape", sorted(WRITTEN_SHORT))
def test_v6_a_text_whose_written_form_holds_no_sum_is_copied_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, escape: str, place: str
) -> None:
    role, text = WRITTEN_SHORT[escape]
    assert LETTER_SUMS[role] not in json.dumps(text).lower()
    record, args = _fixture_case(tmp_path, place, text)
    drawn = _draws(monkeypatch)
    assert _code(_raised(_write, tmp_path, record, args)) == PASSED
    assert drawn[0] == "dormancy"
    body = (tmp_path / "stock" / "december.json").read_bytes()
    assert json.dumps(text)[1:-1].encode() in body


# V6: the SHA-256 of the three files of the present fixture, taken on the code
# before this change from these inputs and this seed. Since then the manifest got
# entries, the input record got a member and a version, and the declaration of the
# invented set got its confirmed pay words.
MANIFEST_BEFORE = "6b28d0069f18c2dd60f18bd41e9cdcdf68dabfbfb87a1a76e086110a05808ddb"
RECORD_BEFORE = "633e12375601e5d37ac852af09429d9d5799e13678a3974cfe898aa1a6619dd1"
FILES_BEFORE = {
    "december.json": "0266bc3861cfe694a04c754c7dad9a263ab78eb8234ea8f31d4fceba0e595334",
    "december_salary_targets.csv": ROWS_BEFORE["december_salary_targets.csv"],
    "december_stock.csv": ROWS_BEFORE["december_stock.csv"],
}


def test_v6_the_three_files_of_the_present_fixture_keep_their_bytes(
    tmp_path: Path,
) -> None:
    record = _record()
    _december(tmp_path, record)
    files = _files(tmp_path / "stock")
    # december.json names the manifest, the record of the build and a sum over
    # itself. Each is today's; with those of that day laid back, and without the one
    # count that the register reader tells since then (decision 0245, here zero),
    # every other byte is the pinned one.
    body = files["stock/december.json"]
    sidecar = json.loads(body)
    assert body == stock._canonical(sidecar)
    closing = sidecar.pop("sha256")
    assert closing == hashlib.sha256(stock._canonical(sidecar)).hexdigest()
    identity = {"build_identity_sha256": record.build_identity_sha256}
    assert sidecar["input_record"] == identity
    assert sidecar["counts"].pop("pending_activity") == 0
    manifest = stock_inputs(tmp_path)[2].sha256
    assert sidecar["input_hashes"]["manifest"] == manifest
    sidecar["input_hashes"]["manifest"] = MANIFEST_BEFORE
    sidecar["input_record"] = {"build_identity_sha256": RECORD_BEFORE}
    sidecar["sha256"] = hashlib.sha256(stock._canonical(sidecar)).hexdigest()
    files["stock/december.json"] = stock._canonical(sidecar)
    assert {
        name.removeprefix("stock/"): hashlib.sha256(body).hexdigest()
        for name, body in files.items()
    } == FILES_BEFORE


def _only_the_door(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the comparison of the handed values by a stand-in that lets all through.

    A refusal of a case can then come from the door of the folder alone.
    """
    monkeypatch.setattr(stock, "check_copied_sums", lambda *handed: None)


def _stopped_at_the_door(
    tmp_path: Path, error: BaseException | None, sums: dict[str, str]
) -> None:
    assert _code(error) == "WorldRefusal:private_sum"
    assert not (tmp_path / "stock").exists()
    assert _shown(error, sums) == []


@pytest.mark.parametrize(("place", "role", "form"), COPIED)
def test_v5_the_door_alone_stops_a_private_sum_in_any_copied_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str, role: str, form: str
) -> None:
    _only_the_door(monkeypatch)
    record = _record({"gender_mix": GENDER_SUM})
    text = FORMS[form](EVERY_SUM[role])
    args = _handed(tmp_path, **_placed(tmp_path, place, text))
    _stopped_at_the_door(tmp_path, _raised(_write, tmp_path, record, args), EVERY_SUM)


@pytest.mark.parametrize("place", ["lineage_text", "lineage_name"])
@pytest.mark.parametrize("escape", sorted(WRITTEN_ONLY))
def test_v5_the_door_alone_stops_a_sum_that_only_the_written_form_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, escape: str, place: str
) -> None:
    _only_the_door(monkeypatch)
    record, args = _fixture_case(tmp_path, place, WRITTEN_ONLY[escape][1])
    error = _raised(_write, tmp_path, record, args)
    _stopped_at_the_door(tmp_path, error, LETTER_SUMS)


@pytest.mark.parametrize("place", REACH_A_FILE)
def test_v5_the_door_alone_stops_a_private_sum_in_a_value_that_becomes_a_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    _only_the_door(monkeypatch)
    record, digest = _row_record(tmp_path, place)
    args, more = _row_args(tmp_path, place, digest)
    error = _raised(_write, tmp_path, record, args, **more)
    _stopped_at_the_door(tmp_path, error, {**EVERY_SUM, "of the place": digest})


def _door_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, dict[str, Any]]:
    """What the writer hands to its door in a lawful build, the door alone on guard."""
    _only_the_door(monkeypatch)
    handed: dict[str, Any] = {}
    door = stock._write_seam

    def spy(
        destination: Path, rows: Any, targets: Any, sidecar: Any, **more: Any
    ) -> None:
        handed["rows"] = [dict(row) for row in rows]
        handed["targets"] = [dict(row) for row in targets]
        handed["sidecar"] = copy.deepcopy(sidecar)
        door(destination, rows, targets, sidecar, **more)

    monkeypatch.setattr(stock, "_write_seam", spy)
    record = _record({"gender_mix": GENDER_SUM})
    built = _raised(_write, tmp_path, record, _handed(tmp_path), "lawful")
    assert _code(built) == PASSED
    monkeypatch.setattr(stock, "_write_seam", door)
    assert handed["rows"] and handed["targets"] and handed["sidecar"]["tables"] == {}
    return record, handed


def _door(folder: Path, record: Any, handed: dict[str, Any]) -> BaseException | None:
    """Hand three values to the door of the December folder; what it raised."""
    return _raised(
        stock._write_seam,
        folder,
        tuple(handed["rows"]),
        tuple(handed["targets"]),
        copy.deepcopy(handed["sidecar"]),
        **_keyword(stock._write_seam, record),
    )


# Made by the program: each column of each row file is a case of its own.
ROW_FILES = dict(zip(stock.TABLES, ("rows", "targets"), strict=True))
ROW_COLUMNS = [
    (name, column) for name, columns in stock.TABLES.items() for column in columns
]


@pytest.mark.parametrize("form", ["small", "capitals"])
@pytest.mark.parametrize(("name", "column"), ROW_COLUMNS)
def test_v5_the_door_alone_refuses_a_private_sum_in_each_column_of_each_row_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, column: str, form: str
) -> None:
    record, handed = _door_inputs(tmp_path, monkeypatch)
    lawful = handed[ROW_FILES[name]]

    def laid(text: str) -> dict[str, Any]:
        return {**handed, ROW_FILES[name]: [{**lawful[0], column: text}, *lawful[1:]]}

    folder = tmp_path / "door"
    error = _door(folder, record, laid(FORMS[form](EVERY_SUM["workforce"])))
    assert _code(error) == "WorldRefusal:private_sum"
    assert not folder.exists()
    assert _shown(error, EVERY_SUM) == []
    # The place reaches the file: a sum that the record does not hold is written.
    other = FORMS[form](OTHER_SUM)
    assert _code(_door(folder, record, laid(other))) == PASSED
    assert other.encode() in (folder / name).read_bytes()


def _places(value: Any, path: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    """Each text of a JSON value by its path, and one further name in each object.

    The last step of a path is the name or the number of a text, or None for a
    name that the case adds to the object.
    """
    if isinstance(value, str):
        yield path
    elif isinstance(value, dict):
        yield (*path, None)
        for name, member in value.items():
            yield from _places(member, (*path, name))
    elif isinstance(value, list):
        for number, member in enumerate(value):
            yield from _places(member, (*path, number))


def _laid(value: Any, path: tuple[Any, ...], text: str) -> Any:
    """A copy of a JSON value with one text laid into one place."""
    changed = copy.deepcopy(value)
    holder = changed
    for step in path[:-1]:
        holder = holder[step]
    if path[-1] is None:
        holder[text] = "SYN-member"
    else:
        holder[path[-1]] = text
    return changed


def _by_a_written_escape(digest: str) -> str:
    """A text that holds no sum and is written with the whole sum, by one escape."""
    return chr(int("f" + digest[:3], 16)) + digest[3:]


DOOR_FORMS: dict[str, Callable[[str], str]] = {
    "small": str,
    "capitals": str.upper,
    "escape": _by_a_written_escape,
}


def test_v5_the_door_alone_refuses_a_private_sum_in_each_text_of_december_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record, handed = _door_inputs(tmp_path, monkeypatch)
    # Made by the program from what the writer handed to its door: every text
    # that it copies, and a name in every object.
    places = list(_places(handed["sidecar"]))
    assert {
        ("input_hashes", "worker_groups"),
        ("input_hashes", "manifest"),
        ("public_lineage", "frame", "dataset"),
        ("public_lineage", None),
        ("counts", None),
        (None,),
    } <= set(places)
    digest = EVERY_SUM["declaration"]
    assert digest not in _by_a_written_escape(digest).lower()
    wrong = []
    for number, path in enumerate(places):
        for form, make in DOOR_FORMS.items():
            folder = tmp_path / f"door-{number}-{form}"
            changed = {
                **handed,
                "sidecar": _laid(handed["sidecar"], path, make(digest)),
            }
            error = _door(folder, record, changed)
            outcome = (_code(error), folder.exists(), _shown(error, EVERY_SUM))
            if outcome != ("WorldRefusal:private_sum", False, []):
                wrong.append((path, form, *outcome))
        # The place reaches the file: a sum that the record does not hold is written.
        folder = tmp_path / f"door-{number}-other"
        changed = {**handed, "sidecar": _laid(handed["sidecar"], path, OTHER_SUM)}
        error = _door(folder, record, changed)
        if (
            error is not None
            or OTHER_SUM.encode() not in (folder / "december.json").read_bytes()
        ):
            wrong.append((path, "other", _code(error)))
    assert wrong == []


MAKERS = {
    "mkdir",
    "makedirs",
    "write_bytes",
    "write_text",
    "touch",
    "rename",
    "symlink_to",
    "hardlink_to",
}


def test_v7_one_place_of_the_file_makes_the_folder_and_writes_into_it() -> None:
    tree = ast.parse(inspect.getsource(stock))
    made: dict[str, list[str]] = {}
    opened = []
    for function in ast.walk(tree):
        if not isinstance(function, ast.FunctionDef):
            continue
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in MAKERS:
                    made.setdefault(function.name, []).append(node.func.attr)
                if node.func.attr == "open":
                    opened.append(node)
    # One call makes the folder and one call writes: each file by the same line.
    assert made == {"_write_seam": ["mkdir", "write_bytes"]}
    # A file is opened for reading alone: no mode is handed.
    modes = [k for node in opened for k in node.keywords if k.arg == "mode"]
    assert opened and not modes and not any(node.args for node in opened)
    assert not any(
        isinstance(node, ast.Name) and node.id == "open" for node in ast.walk(tree)
    )


def _guard() -> Callable[[Any, dict[str, bytes]], None]:
    guard = getattr(stock, "check_written_sums", None)
    assert guard is not None, "the writer has no guard at its door"
    return guard


THIRD_FILE = "SYN-third.csv"


@pytest.mark.parametrize("form", ["small", "capitals"])
def test_v7_a_third_file_among_the_payloads_refuses_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    guard = _guard()
    record, handed = _door_inputs(tmp_path, monkeypatch)
    bodies = [
        b"SYN-column\n" + FORMS[form](EVERY_SUM["companies"]).encode() + b"\n",
        b"SYN-column\n" + FORMS[form](OTHER_SUM).encode() + b"\n",
    ]
    seen: list[dict[str, bytes]] = []

    def third(held: Any, payloads: dict[str, bytes]) -> None:
        """Lay one more file among the payloads, then ask the guard itself."""
        payloads[THIRD_FILE] = bodies[len(seen)]
        seen.append(payloads)
        guard(held, payloads)

    monkeypatch.setattr(stock, "check_written_sums", third)
    folder = tmp_path / "door"
    error = _door(folder, record, handed)
    assert _code(error) == "WorldRefusal:private_sum"
    assert not folder.exists()
    assert _shown(error, EVERY_SUM) == []
    # The stand-in reaches the writer: a third file without a private sum is
    # written, and each file holds the very bytes that the guard looked at.
    assert _code(_door(folder, record, handed)) == PASSED
    assert sorted(seen[1]) == sorted([*stock.TABLES, "december.json", THIRD_FILE])
    assert {
        name.removeprefix("door/"): body for name, body in _files(folder).items()
    } == seen[1]


def _by_escapes_alone(text: str) -> str:
    """Each sign of a text as its JSON escape of four signs."""
    return "".join(f"\\u{ord(sign):04x}" for sign in text)


# R10: finished bytes of a JSON file in which a sum is written by escapes alone;
# the present writer never makes such bytes.
ESCAPED_FILES = {
    "member": '{"SYN-member":"%s"}',
    "name": '{"%s":0}',
    "nested": '{"SYN-list":[{"SYN-member":["SYN-sum:%s"]}]}',
    "doubled_name": '{"SYN-member":"%s","SYN-member":"SYN-later"}',
}


@pytest.mark.parametrize("form", ["small", "capitals"])
@pytest.mark.parametrize("place", sorted(ESCAPED_FILES))
def test_v8_the_guard_reads_a_json_file_back_and_undoes_its_escapes(
    place: str, form: str
) -> None:
    guard = _guard()
    record = _record({"gender_mix": GENDER_SUM})
    wrong = []
    for role, digest in sorted(EVERY_SUM.items()):
        body = (ESCAPED_FILES[place] % _by_escapes_alone(FORMS[form](digest))).encode()
        # The bytes hold no sum in any letter form; the texts read back do.
        assert _held(body, EVERY_SUM) == []
        error = _raised(guard, record, {"december.json": body})
        if (_code(error), _shown(error, EVERY_SUM)) != ("WorldRefusal:private_sum", []):
            wrong.append((role, _code(error)))
    assert wrong == []
    # The same bytes with a sum that the record does not hold pass.
    other = (ESCAPED_FILES[place] % _by_escapes_alone(FORMS[form](OTHER_SUM))).encode()
    assert _code(_raised(guard, record, {"december.json": other})) == PASSED
    # A row file is not read back: its bytes are looked at as they stand.
    rows = (ESCAPED_FILES[place] % _by_escapes_alone(EVERY_SUM["workforce"])).encode()
    assert _code(_raised(guard, record, {"december_stock.csv": rows})) == PASSED


@pytest.mark.parametrize(
    "body", [b"", b"{", b'{"SYN-member":', b"\xff\xfe", b'{"SYN-member":"\\u00"}']
)
def test_v8_a_json_file_that_cannot_be_read_back_refuses(body: bytes) -> None:
    guard = _guard()
    error = _raised(guard, _record(), {"december.json": body})
    assert _code(error) == "WorldRefusal:private_sum"
    assert error is not None
    assert error.__cause__ is None and error.__context__ is None
    # The same bytes as a row file are looked at as they stand, and pass.
    assert _code(_raised(guard, _record(), {"december_stock.csv": body})) == PASSED
