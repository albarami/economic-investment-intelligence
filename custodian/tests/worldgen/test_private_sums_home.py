"""The raw sums of the private set stand only in the input record.

Decision 0241 item 8. Every file, sum, name and number here is invented. A raw
sum is the SHA-256 of the bytes of the declaration or of one member of the set:
whoever holds one can test a guess of the file against it.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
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
from hypothesis import given, settings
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
    [stock.build_december_stock, stock.read_december_stock, reference._prepare],
    ids=["build_december_stock", "read_december_stock", "pay_prepare"],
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


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("side", ["table", "record"])
def test_t4_a_changed_sum_of_the_salary_table_refuses_as_a_changed_input(
    tmp_path: Path, name: str, side: str
) -> None:
    # Either the handed table has another raw sum than the record holds, or the
    # record of the whole build holds another one than the table has.
    record = _record({"salary_spread": OTHER_SUM} if side == "record" else None)
    inputs = _pay_inputs(tmp_path, record)
    rightful = _with_record(inputs, _record())
    if side == "table":
        salary = replace(inputs["further"].salary, sha256=OTHER_SUM)
        inputs["further"] = replace(inputs["further"], salary=salary)
    if name == "read_reference" and side == "table":
        assert _code(_raised(reference.build_reference, **rightful)) == PASSED
    before = _tree(tmp_path)
    error = _call(name, inputs)
    assert _code(error) == "WorldRefusal:PAY_INPUT_HASH"
    assert _tree(tmp_path) == before
    assert _shown(error, {**SUMS, "other": OTHER_SUM}) == []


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
    inputs = _pay_inputs(tmp_path, _record({"salary_spread": None}))
    assert _code(_call(name, inputs)) == "SealedWorldError:RECORD_BINDING"
    assert not inputs["destination"].exists()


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
