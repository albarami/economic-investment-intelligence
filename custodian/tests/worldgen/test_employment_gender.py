"""Private employment draw tested on invented declarations and workers only."""

import hashlib
import json

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.further import GenderState


def digest(value):
    from eii_custodian.worldgen.employment.stock import _canonical

    return hashlib.sha256(_canonical(value)).hexdigest()


def refusal(call):
    try:
        call()
    except ValueError as error:
        return str(error)
    except Exception as error:
        return type(error).__name__
    return "not_refused"


@pytest.mark.parametrize(
    "field,value",
    [
        ("version", ""),
        ("version", 5),
        ("period", ""),
        ("period", 5),
        ("population", ""),
        ("population", 5),
        ("null", "invented"),
        ("codes", ()),
        ("codes", ("",)),
        ("codes", (None,)),
        ("weight_kind", "invented"),
        ("category_codes", ()),
        ("category_codes", (("c1", "g1"), ("c1", "g2"))),
        ("category_codes", (("c1", "g1"),)),
        ("occupations", (("", "1"),)),
        ("activities", (("A", ""),)),
        ("columns", (("invented",),)),
        ("codes", None),
        ("codes", 5),
        ("occupations", (None,)),
    ],
)
def test_T2_broken_declarations(tmp_path, field, value):
    from dataclasses import replace

    from eii_custodian.worldgen.employment.gender import prepare_gender

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    assert (
        refusal(lambda: prepare_gender(state, replace(declaration, **{field: value})))
        == "GENDER_DECLARATION_INVALID"
    )


@pytest.mark.parametrize("weight", [0.5, "9" * 5000])
def test_T2_malformed_weight(tmp_path, weight):
    from eii_custodian.worldgen.employment.gender import prepare_gender

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    state = changed_rows(state, lambda rows: rows[0].update(invented_weight=weight))
    assert (
        refusal(lambda: prepare_gender(state, declaration)) == "GENDER_WEIGHT_INVALID"
    )


@pytest.mark.parametrize("dimension", ["occupations", "activities"])
def test_T2_mapped_pool_refuses(tmp_path, dimension):
    from dataclasses import replace

    from eii_custodian.worldgen.employment.gender import prepare_gender

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    pairs = getattr(declaration, dimension)
    changed = replace(declaration, **{dimension: ((pairs[0][0], "*"), *pairs[1:])})
    assert refusal(lambda: prepare_gender(state, changed)) == "GENDER_SHAPE_UNSUPPORTED"


def invented_gender(tmp_path):
    from dataclasses import make_dataclass

    from custodian.tests.test_calibration_further import _decl, _load, _world, _write

    from eii_custodian.conformance import models

    declaration_type = getattr(
        models,
        "GenderDeclaration",
        make_dataclass(
            "InventedDeclaration",
            [
                (name, object)
                for name in "confirmed version columns codes category_codes occupations activities weight_kind normalisation null period population".split()
            ],
        ),
    )
    columns = (
        ("invented_occ", "occupation_group"),
        ("invented_act", "activity"),
        ("invented_cat", "category"),
        ("invented_weight", "whole"),
    )
    declaration = declaration_type(
        confirmed=True,
        version="invented_v1",
        columns=columns,
        codes=("g1", "g2"),
        category_codes=(("c1", "g1"), ("c2", "g2")),
        occupations=tuple((str(i), str(i)) for i in range(4)),
        activities=(("A", "A"), ("B", "B")),
        weight_kind="whole",
        normalisation="count",
        null="",
        period="2026",
        population="invented_workers",
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    spec = _decl("gender_mix", "invented_gender.csv", columns)
    spec.update(period="2026", population="invented_workers")
    _world(tmp_path, gender=spec)
    _write(
        tmp_path / "invented_gender.csv",
        tuple(n for n, _ in columns),
        tuple(
            (str(occ), act, cat, weight)
            for occ in range(4)
            for act in ("A", "B")
            for cat, weight in (("c1", "1"), ("c2", "3"))
        ),
    )
    return _load(tmp_path).gender, declaration


def changed_rows(state, change):
    from dataclasses import replace

    rows = [dict(row) for row in state.table.rows]
    change(rows)
    return replace(state, table=replace(state.table, rows=tuple(rows)))


def test_T2_absent_preparation():
    from eii_custodian.worldgen.employment.gender import prepare_gender

    prepared = prepare_gender(GenderState("not_drawn", None))
    assert prepared.status == "not_drawn"
    assert prepared.strata == {}
    assert prepared.metadata() == {
        "status": "not_drawn",
        "method": "employment.gender",
        "version": "1",
    }


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("source", "GENDER_SOURCE_FORBIDDEN"),
        ("state", "GENDER_STATE_INVALID"),
        ("table_absent", "GENDER_STATE_INVALID"),
        ("role", "GENDER_SOURCE_FORBIDDEN"),
        ("declaration", "GENDER_DECLARATION_REQUIRED"),
        ("confirmation", "GENDER_DECLARATION_REQUIRED"),
        ("codes", "GENDER_DECLARATION_INVALID"),
        ("normalisation", "GENDER_DECLARATION_INVALID"),
        ("period", "GENDER_SHAPE_UNSUPPORTED"),
        ("population", "GENDER_SHAPE_UNSUPPORTED"),
        ("columns", "GENDER_SHAPE_UNSUPPORTED"),
        ("chain_absent", "incomplete_source_chain"),
        ("chain_digest", "incomplete_source_chain"),
        ("chain_public", "PUBLIC_SEX_JOIN_FORBIDDEN"),
        ("chain_role", "GENDER_SOURCE_FORBIDDEN"),
        ("category", "GENDER_CODE_UNCONFIRMED"),
        ("pool", "GENDER_SHAPE_UNSUPPORTED"),
        ("weight", "GENDER_WEIGHT_INVALID"),
        ("zero", "GENDER_WEIGHT_INVALID"),
        ("duplicate", "GENDER_WEIGHT_INVALID"),
    ],
)
def test_T2_refusals(tmp_path, fault, reason):
    from dataclasses import replace

    from eii_custodian.worldgen.employment.gender import prepare_gender

    state, declaration = invented_gender(tmp_path)
    if fault == "source":
        state = object()
    elif fault == "state":
        state = replace(state, status="invented")
    elif fault == "table_absent":
        state = replace(state, table=None)
    elif fault == "role":
        state = replace(state, table=replace(state.table, role="nationality_mix"))
    elif fault == "declaration":
        declaration = None
    elif fault == "confirmation":
        declaration = replace(declaration, confirmed=False)
    elif fault == "codes":
        declaration = replace(declaration, codes=("g1", "g1"))
    elif fault == "normalisation":
        declaration = replace(declaration, normalisation="invented")
    elif fault == "period":
        declaration = replace(declaration, period="2025")
    elif fault == "population":
        declaration = replace(declaration, population="invented_other")
    elif fault == "columns":
        declaration = replace(declaration, columns=())
    elif fault == "chain_absent":
        state = replace(state, chain=())
    elif fault.startswith("chain_"):
        changes = {
            "chain_digest": {"sha256": "b" * 64},
            "chain_public": {"publisher": "Public"},
            "chain_role": {"source_id": "invented_other"},
        }
        state = replace(state, chain=(replace(state.chain[0], **changes[fault]),))
    elif fault == "duplicate":
        state = changed_rows(state, lambda rows: rows.append(rows[0]))
    elif fault == "zero":
        state = changed_rows(
            state, lambda rows: [r.update(invented_weight="0") for r in rows]
        )
    else:
        changes = {
            "category": {"invented_cat": "invented_unknown"},
            "pool": {"invented_act": "*"},
            "weight": {"invented_weight": "0.5"},
        }
        state = changed_rows(state, lambda rows: rows[0].update(changes[fault]))
    assert refusal(lambda: prepare_gender(state, declaration)) == reason


def test_T3_december_isolation(tmp_path, monkeypatch):
    from eii_custodian.worldgen.employment import stock as stock_module

    requested_streams = []
    original_stream = stock_module.stream

    def traced_stream(seed, name):
        requested_streams.append(name)
        return original_stream(seed, name)

    monkeypatch.setattr(stock_module, "stream", traced_stream)
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.stock import build_december_stock

    state, declaration = invented_gender(tmp_path / "input")
    from eii_custodian.worldgen.employment.gender import prepare_gender

    prepare_gender(state, declaration)
    args = stock_inputs(tmp_path)
    absent = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "absent",
        input_record=stock_record(args[1]),
    )
    drawn = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "drawn",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
    )

    def without_gender(result):
        return [{k: v for k, v in row.items() if k != "gender"} for row in result.stock]

    assert without_gender(absent) == without_gender(drawn)
    assert absent.targets == drawn.targets
    assert absent.sidecar["continuation"] == drawn.sidecar["continuation"]
    assert absent.sidecar["counts"] == drawn.sidecar["counts"]
    assert dict(absent.sidecar["counts"]) == {
        "biz_register": 12,
        "drawn_dormant": 0,
        "fc_register": 2,
        "financial_centre_without_jobs": 2,
        "later_issue": 1,
        "missing_activity": 3,
        "no_date": 2,
        "no_point": 1,
        "not_dormant_without_jobs": 7,
        "outside_frame": 1,
        "unmapped_activity": 1,
        "pending_activity": 0,
        "unmapped_companies": 2,
        "with_jobs": 4,
        "without_usable_number": 4,
    }
    assert {k: dict(v) for k, v in absent.sidecar["continuation"].items()} == {
        "E": {
            "counter": 14,
            "kind": "E",
            "seed_hash": "2d62cd9d78c8b497f8034da00860ba01f337d7f24c8537b54321ebe4453516f2",
            "version": "december.v1",
        },
        "L": {
            "counter": 14,
            "kind": "L",
            "seed_hash": "048d6711453a95b53d30f4ff16d997b620d5aeb683460247f0adde35561264ab",
            "version": "december.v1",
        },
        "P": {
            "counter": 7,
            "kind": "P",
            "seed_hash": "e504dc57655c63ad866e336c8b05e9dea65f8f98633a22a5b90abc0db29e02ec",
            "version": "december.v1",
        },
    }
    assert all(row["gender"] == "" for row in absent.stock)
    assert all(row["gender"] in declaration.codes for row in drawn.stock)
    assert "gender" in requested_streams
    assert (
        digest(without_gender(absent))
        == "5a9f590ad2878e503d32a4ee93bae8c171a55b13f830aebe727e30010de7061f"
    )
    assert (
        digest([dict(row) for row in absent.targets])
        == "2ef908061f62a55a53f9657e8970ab542ea72e2bd08854de15d10b649c7c252c"
    )


def test_T4_missing_before_draw(tmp_path, monkeypatch):
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment import stock

    state, declaration = invented_gender(tmp_path / "input")
    from eii_custodian.worldgen.employment.gender import prepare_gender

    prepare_gender(state, declaration)
    state = changed_rows(
        state,
        lambda rows: rows.__setitem__(
            slice(None), [r for r in rows if r["invented_occ"] != "3"]
        ),
    )
    args = stock_inputs(tmp_path)

    def no_draw(*args):
        raise AssertionError("missing stratum must refuse before any draw")

    monkeypatch.setattr(stock, "stream", no_draw)
    with pytest.raises(ValueError, match=r"^GENDER_STRATUM_MISSING$"):
        stock.build_december_stock(
            *args,
            seed="SYN-seed",
            destination=tmp_path / "out",
            gender=state,
            gender_declaration=declaration,
            input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
        )


def test_T4_unused_stratum_may_be_missing(tmp_path):
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.stock import build_december_stock

    state, declaration = invented_gender(tmp_path / "input")
    from eii_custodian.worldgen.employment.gender import prepare_gender

    prepare_gender(state, declaration)
    state = changed_rows(
        state,
        lambda rows: rows.__setitem__(
            slice(None), [r for r in rows if r["invented_occ"] != "0"]
        ),
    )
    assert build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(
            stock_inputs(tmp_path)[1], {"gender_mix": state.table.sha256}
        ),
    ).stock


def test_T5_walk_people(tmp_path):
    from collections import defaultdict
    from dataclasses import replace

    from custodian.tests.worldgen.test_month_spells import (
        DEFAULT,
        GROUPS,
        SEED,
        transitions,
        world,
    )

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import derive_spells

    state, declaration = invented_gender(tmp_path / "input")
    prepared = prepare_gender(state, declaration)
    december, companies = world(300)
    absent = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    december = replace(
        december,
        stock=tuple(
            {**row, "gender": "g1" if i % 2 else "g2"}
            for i, row in enumerate(december.stock)
        ),
        sidecar={**december.sidecar, "gender": {"status": "drawn"}},
    )
    drawn = derive_spells(
        december, companies, DEFAULT, GROUPS, seed=SEED, gender=prepared
    )

    def without(walk):
        return tuple(
            replace(spell, row={k: v for k, v in spell.row.items() if k != "gender"})
            for spell in walk.spells
        )

    assert without(absent) == without(drawn)
    assert absent.flows == drawn.flows
    assert absent.state == drawn.state
    assert absent.state == {
        "version": "december.v1",
        "seed_hash": "2f1dbb48663cf6d2707d3507270e385dea3e7dd603b3e1772a0159b6adeb9193",
        "kind": "P",
        "counter": 369,
    }
    assert (
        digest(
            [
                {
                    "row": {k: v for k, v in spell.row.items() if k != "gender"},
                    "place": spell.place,
                    "first": spell.first,
                    "last": spell.last,
                }
                for spell in absent.spells
            ]
        )
        == "35cf5eeebf825064e906de887b1607aba118337642b159e3c07b9a8aa5479743"
    )
    genders = defaultdict(set)
    for spell in drawn.spells:
        genders[spell.row["person_id"]].add(spell.row["gender"])
    assert all(len(values) == 1 for values in genders.values())
    assert transitions(drawn)
    initial = {row["person_id"] for row in december.stock}
    assert any(spell.row["person_id"] not in initial for spell in drawn.spells)
    assert any(
        spell.last is not None and spell.row["person_id"] not in initial
        for spell in drawn.spells
    )


def test_T6_section_and_new_person(tmp_path):
    from dataclasses import replace

    from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED, world

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import derive_spells

    state, declaration = invented_gender(tmp_path / "input")
    state = changed_rows(
        state,
        lambda rows: [
            r.update(
                invented_weight="1"
                if (r["invented_act"] == "A") == (r["invented_cat"] == "c1")
                else "0"
            )
            for r in rows
        ],
    )
    prepared = prepare_gender(state, declaration)
    december, companies = world(300)
    companies = {
        eid: replace(company, section="A" if i % 2 else "B")
        for i, (eid, company) in enumerate(companies.items())
    }
    # Hand-made December people deliberately differ from the only earlier draw.
    december = replace(
        december,
        stock=tuple(
            {
                **row,
                "gender": "g2"
                if companies[row["establishment_id"]].section == "A"
                else "g1",
            }
            for row in december.stock
        ),
        sidecar={**december.sidecar, "gender": {"status": "drawn"}},
    )
    walk = derive_spells(
        december, companies, DEFAULT, GROUPS, seed=SEED, gender=prepared
    )
    initial = {row["person_id"] for row in december.stock}
    new = [spell for spell in walk.spells if spell.row["person_id"] not in initial]
    assert new
    for spell in new:
        # Backward creation is at the latest spell; earlier moves keep that draw.
        first = max(
            s.first for s in new if s.row["person_id"] == spell.row["person_id"]
        )
        if spell.first == first:
            assert spell.row["gender"] == (
                "g1"
                if companies[spell.row["establishment_id"]].section == "A"
                else "g2"
            )


@pytest.mark.parametrize("empty", [False, True])
def test_T5_status_mismatch(tmp_path, empty):
    from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED, world

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import derive_spells

    state, declaration = invented_gender(tmp_path / "input")
    prepared = prepare_gender(state, declaration)
    december, companies = world(0 if empty else 300)
    with pytest.raises(ValueError, match=r"^GENDER_COVERAGE_MISMATCH$"):
        derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED, gender=prepared)


def test_T10_private_text_and_sidecar(tmp_path, caplog):
    import json
    from dataclasses import replace
    from random import Random

    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender
    from eii_custodian.worldgen.employment.stock import build_december_stock

    state, declaration = invented_gender(tmp_path / "input")
    prepared = prepare_gender(state, declaration)
    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(
            stock_inputs(tmp_path)[1], {"gender_mix": state.table.sha256}
        ),
    )
    captured = refusal(
        lambda: draw_gender(
            prepared,
            "invented_missing_occupation",
            "invented_missing_activity",
            Random(1),
        )
    )
    assert captured == "GENDER_STRATUM_MISSING"
    assert prepared.metadata() == {
        "status": "drawn",
        "method": "employment.gender",
        "version": "1",
    }
    assert dict(result.sidecar["gender"]) == prepared.metadata()
    assert state.table.sha256 not in json.dumps(dict(result.sidecar["gender"]))
    assert (
        "g1"
        not in repr(declaration)
        + str(declaration)
        + repr(prepared)
        + str(prepared)
        + caplog.text
    )
    assert "invented_missing_occupation" not in captured
    with pytest.raises(ValueError, match=r"^GENDER_DECLARATION_REQUIRED$"):
        prepare_gender(state, replace(declaration, confirmed=False))


def test_T10_spell_text():
    from eii_custodian.worldgen.employment.spells import Spell, _Current

    row = {
        "person_id": "SYN-person-text-control",
        "gender": "g1",
        "occupation_group": "invented_occ_control",
    }
    objects = (Spell(row, "SYN-place", 1, None), _Current(row, "SYN-place", None))
    exposed = any(
        token in repr(value) + str(value)
        for value in objects
        for token in ("g1", "SYN-person-text-control", "invented_occ_control")
    )
    assert not exposed


@pytest.mark.parametrize(
    "weights",
    [
        ("0.1",) * 10,
        ("0.50000000000000005", "0.250000000000000025", "0.249999999999999925"),
    ],
    ids=["tenths", "rounding-edge"],
)
def test_T11_exact_weights(tmp_path, weights):
    from dataclasses import replace
    from fractions import Fraction
    from random import Random

    from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender

    state, declaration = invented_gender(tmp_path)
    # Retain the tenths control and add a total that floats cannot preserve.
    assert sum(map(Fraction, weights), Fraction(0)) == 1
    if len(weights) == 3:
        assert sum(map(float, weights)) != 1
    rows = tuple(
        {
            "invented_occ": "1",
            "invented_act": "A",
            "invented_cat": f"c{i}",
            "invented_weight": weight,
        }
        for i, weight in enumerate(weights)
    )
    table = replace(
        state.table,
        columns=tuple(
            replace(c, kind="share") if c.kind == "whole" else c
            for c in state.table.columns
        ),
        rows=rows,
    )
    declaration = replace(
        declaration,
        codes=tuple(f"g{i}" for i in range(len(weights))),
        category_codes=tuple((f"c{i}", f"g{i}") for i in range(len(weights))),
        columns=tuple(
            (name, "share" if kind == "whole" else kind)
            for name, kind in declaration.columns
        ),
        weight_kind="share",
        normalisation="unit",
    )
    state = replace(state, table=table)
    prepared = prepare_gender(state, declaration)
    reversed_prepared = prepare_gender(
        replace(state, table=replace(table, rows=rows[::-1])), declaration
    )
    assert prepared.strata == reversed_prepared.strata

    def draws(p):
        rng = Random(12)
        return [draw_gender(p, "1", "A", rng) for _ in range(50)]

    assert draws(prepared) == draws(reversed_prepared)
    assert set(draws(prepared)) <= set(declaration.codes)


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("absent_chain", "GENDER_STATE_INVALID"),
        ("incomplete_chain", "incomplete_source_chain"),
        ("invalid_chain_hash", "incomplete_source_chain"),
        ("private_licence", "PUBLIC_SEX_JOIN_FORBIDDEN"),
        ("private_dataset", "GENDER_SOURCE_FORBIDDEN"),
        ("kinds", "GENDER_SHAPE_UNSUPPORTED"),
        ("names", "GENDER_SHAPE_UNSUPPORTED"),
        ("row_shape", "GENDER_SHAPE_UNSUPPORTED"),
        ("occupation", "GENDER_SHAPE_UNSUPPORTED"),
        ("activity", "GENDER_SHAPE_UNSUPPORTED"),
        ("empty", "GENDER_WEIGHT_INVALID"),
        ("unit_sum", "GENDER_WEIGHT_INVALID"),
    ],
)
def test_T2_remaining_branches(tmp_path, fault, reason):
    from dataclasses import replace

    from eii_custodian.worldgen.employment.gender import prepare_gender

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    if fault == "absent_chain":
        state = replace(state, status="not_drawn", table=None)
    elif fault in (
        "incomplete_chain",
        "invalid_chain_hash",
        "private_licence",
        "private_dataset",
    ):
        field, value = {
            "incomplete_chain": ("retrieved", ""),
            "invalid_chain_hash": ("sha256", "invalid"),
            "private_licence": ("licence", "Public"),
            "private_dataset": ("dataset", "invented_other"),
        }[fault]
        state = replace(state, chain=(replace(state.chain[0], **{field: value}),))
    elif fault in ("kinds", "names"):
        columns = list(state.table.columns)
        if fault == "kinds":
            columns[0] = replace(columns[0], kind="invented_kind")
        else:
            columns[0] = replace(columns[0], name=columns[1].name)
        state = replace(state, table=replace(state.table, columns=tuple(columns)))
        declaration = replace(
            declaration, columns=tuple((col.name, col.kind) for col in columns)
        )
        if fault == "names":
            state = replace(
                state,
                table=replace(
                    state.table,
                    rows=tuple(
                        {
                            key: value
                            for key, value in row.items()
                            if key != "invented_occ"
                        }
                        for row in state.table.rows[:2]
                    ),
                ),
            )
            declaration = replace(declaration, occupations=(("A", "0"),))
    elif fault == "empty":
        state = changed_rows(state, lambda rows: rows.clear())
    elif fault == "row_shape":
        state = changed_rows(state, lambda rows: rows[0].pop("invented_cat"))
    elif fault == "occupation":
        state = changed_rows(
            state, lambda rows: rows[0].update(invented_occ="invented_unknown")
        )
    elif fault == "activity":
        state = changed_rows(
            state, lambda rows: rows[0].update(invented_act="invented_unknown")
        )
    else:
        state = changed_rows(
            state,
            lambda rows: [
                row.update(
                    invented_weight="0.25" if row["invented_cat"] == "c1" else "0.75"
                )
                for row in rows
            ],
        )
        state = replace(
            state,
            table=replace(
                state.table,
                columns=tuple(
                    replace(c, kind="share") if c.kind == "whole" else c
                    for c in state.table.columns
                ),
            ),
        )
        declaration = replace(
            declaration,
            columns=tuple(
                (n, "share" if k == "whole" else k) for n, k in declaration.columns
            ),
            weight_kind="share",
            normalisation="unit",
        )
        prepare_gender(state, declaration)
        state = changed_rows(state, lambda rows: rows[0].update(invented_weight="0.20"))
    assert refusal(lambda: prepare_gender(state, declaration)) == reason


def test_T2_draw_range_guard(tmp_path):
    from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender

    state, declaration = invented_gender(tmp_path)
    prepared = prepare_gender(state, declaration)

    class OutsideRange:
        def randrange(self, stop):
            return stop

    assert (
        refusal(lambda: draw_gender(prepared, "1", "A", OutsideRange()))
        == "GENDER_WEIGHT_INVALID"
    )


def test_T2_wrong_declaration_type_and_public_branch(tmp_path):
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.stock import build_december_stock

    state, declaration = invented_gender(tmp_path / "input")
    prepare_gender(state, declaration)
    assert (
        refusal(lambda: prepare_gender(state, object())) == "GENDER_DECLARATION_INVALID"
    )
    args = stock_inputs(tmp_path)
    args[5]["gender"] = args[5]["frame"]
    assert (
        refusal(
            lambda: build_december_stock(
                *args,
                seed="SYN-seed",
                destination=tmp_path / "out",
                input_record=stock_record(args[1]),
            )
        )
        == "PUBLIC_SEX_JOIN_FORBIDDEN"
    )


def test_T9_stock_key_guard(tmp_path, monkeypatch):
    from eii_custodian.conformance.constants import GRAIN_KEYS
    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.stock import validate_stock

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    monkeypatch.setitem(GRAIN_KEYS, "employment_spell", ("gender",))
    assert refusal(lambda: validate_stock((), {})) == "GENDER_JOIN_FORBIDDEN"


def test_T8_stock_unknown_status_empty(tmp_path):
    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.stock import validate_stock

    state, declaration = invented_gender(tmp_path)
    prepare_gender(state, declaration)
    assert (
        refusal(lambda: validate_stock((), {}, gender_status="invented"))
        == "GENDER_COVERAGE_MISMATCH"
    )


def test_T5_hand_changed_person_refuses(tmp_path):
    from collections import Counter
    from dataclasses import replace

    from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED, world

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import check_spells, derive_spells

    state, declaration = invented_gender(tmp_path / "input")
    prepared = prepare_gender(state, declaration)
    december, companies = world(300)
    december = replace(
        december,
        stock=tuple({**r, "gender": "g1"} for r in december.stock),
        sidecar={**december.sidecar, "gender": {"status": "drawn"}},
    )
    walk = derive_spells(
        december, companies, DEFAULT, GROUPS, seed=SEED, gender=prepared
    )
    counts = Counter(s.row["person_id"] for s in walk.spells)
    earlier = next(
        s for s in walk.spells if s.last is not None and counts[s.row["person_id"]] > 1
    )
    changed = replace(
        earlier,
        row={**earlier.row, "gender": "g1" if earlier.row["gender"] == "g2" else "g2"},
    )
    bad = replace(
        walk, spells=tuple(changed if s is earlier else s for s in walk.spells)
    )
    assert (
        refusal(lambda: check_spells(bad, december, companies, gender=prepared))
        == "GENDER_COVERAGE_MISMATCH"
    )


def test_T5_hand_walk_and_new_person(tmp_path, monkeypatch):
    from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED

    from eii_custodian.worldgen.employment import spells
    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
    from eii_custodian.worldgen.employment.stock import StockResult

    state, declaration = invented_gender(tmp_path)
    state = changed_rows(
        state,
        lambda rows: [
            row.update(
                invented_weight="1"
                if (row["invented_act"] == "A") == (row["invented_cat"] == "c1")
                else "0"
            )
            for row in rows
        ],
    )
    prepared = prepare_gender(state, declaration)
    people, establishments = (
        IdentifierSequence(SEED, "P"),
        IdentifierSequence(SEED, "E"),
    )
    persons, places = (
        [people.next() for _ in range(3)],
        [establishments.next() for _ in range(3)],
    )
    companies = {
        eid: spells.CompanyMonths(
            "SYN-L-" + str(i),
            "A" if i == 0 else "B",
            24 if i == 0 else None,
            None,
            "SYN-row-" + str(i),
        )
        for i, eid in enumerate(places)
    }
    rows = tuple(
        {
            "person_id": person,
            "registration_number": companies[eid].registration_number,
            "establishment_id": eid,
            "occupation_group": "1",
            "employer_sector": "private",
            "worksite_basis": "unknown",
            "gender": code,
            "nationality_group": GROUPS.keys[0],
        }
        for person, eid, code in zip(persons, places, ("g1", "g2", "g1"), strict=True)
    )
    december = StockResult(
        rows, (), {"continuation": {"P": people.state()}, "gender": {"status": "drawn"}}
    )
    new_person = people.next()
    flows = tuple(
        spells.Flow(
            month,
            3,
            2 if month == 24 else 0,
            1 if month == 24 else 0,
            2 if month == 23 else 0,
            1 if month == 23 else 0,
        )
        for month in range(1, 25)
    )
    monkeypatch.setattr(spells, "flow_table", lambda *_: spells.FlowTable(flows, 0, ()))

    def step(month, *_):
        if month == 23:
            return spells._Attempt((2,), [0, 1], [1, 2], [(0, 1)], {2})
        return spells._Attempt((0, 1, 2), [], [], [], set())

    monkeypatch.setattr(spells, "_draw_month", step)
    walk = spells.derive_spells(
        december, companies, DEFAULT, GROUPS, seed=SEED, gender=prepared
    )
    actual = {
        (
            s.row["person_id"],
            s.row["establishment_id"],
            s.first,
            s.last,
            s.row["gender"],
        )
        for s in walk.spells
    }
    assert actual == {
        (persons[0], places[0], 24, None, "g1"),
        (persons[0], places[1], 1, 23, "g1"),
        (persons[1], places[1], 24, None, "g2"),
        (persons[2], places[2], 1, None, "g1"),
        (new_person, places[2], 1, 23, "g2"),
    }
    assert walk.state["counter"] == 4


@settings(max_examples=12, deadline=None)
@given(
    st.integers(min_value=0, max_value=20),
    st.integers(min_value=1, max_value=20),
    st.booleans(),
)
def test_T11_property_weights(first, second, shares):
    from dataclasses import replace
    from fractions import Fraction
    from pathlib import Path
    from random import Random
    from tempfile import TemporaryDirectory

    from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender

    with TemporaryDirectory() as folder:
        state, declaration = invented_gender(Path(folder))
        weights = [
            str(Fraction(n, first + second)) if shares else str(n)
            for n in (first, second)
        ]
        state = changed_rows(
            state,
            lambda rows: [
                row.update(
                    invented_weight=weights[0 if row["invented_cat"] == "c1" else 1]
                )
                for row in rows
            ],
        )
        if shares:
            state = replace(
                state,
                table=replace(
                    state.table,
                    columns=tuple(
                        replace(c, kind="share") if c.kind == "whole" else c
                        for c in state.table.columns
                    ),
                ),
            )
            declaration = replace(
                declaration,
                columns=tuple(
                    (n, "share" if k == "whole" else k) for n, k in declaration.columns
                ),
                weight_kind="share",
                normalisation="unit",
            )
        prepared = prepare_gender(state, declaration)
        reverse = prepare_gender(
            replace(state, table=replace(state.table, rows=state.table.rows[::-1])),
            declaration,
        )
        a, b = Random(31), Random(31)
        drawn = [draw_gender(prepared, "1", "A", a) for _ in range(40)]
        assert drawn == [draw_gender(reverse, "1", "A", b) for _ in range(40)]
        assert set(drawn) <= ({"g1", "g2"} if first else {"g2"})


@pytest.mark.parametrize(
    "status,value,reason",
    [
        ("not_drawn", "g1", "GENDER_COVERAGE_MISMATCH"),
        ("drawn", "", "GENDER_COVERAGE_MISMATCH"),
        ("drawn", "invented_unknown", "GENDER_CODE_UNCONFIRMED"),
    ],
)
def test_T8_stock_cells(tmp_path, status, value, reason):
    from custodian.tests.test_worldgen_stock import stock_inputs

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.stock import (
        _write_seam,
        build_december_stock,
        read_december_stock,
        validate_stock,
    )

    state, declaration = invented_gender(tmp_path / "input")
    prepare_gender(state, declaration)
    result = build_december_stock(
        *stock_inputs(tmp_path),
        seed="SYN-seed",
        destination=tmp_path / "out",
        **(
            {"gender": state, "gender_declaration": declaration}
            if status == "drawn"
            else {}
        ),
        input_record=stock_record(
            stock_inputs(tmp_path)[1], {"gender_mix": state.table.sha256}
        ),
    )
    row = {**result.stock[0], "gender": value}
    keys = {r["establishment_id"]: r["registration_number"] for r in result.stock}
    with pytest.raises(ValueError, match=r"^" + reason + "$"):
        validate_stock(
            (row,), keys, gender_status=status, gender_declaration=declaration
        )
    sidecar = json.loads((tmp_path / "out/december.json").read_text())
    sidecar.pop("sha256")
    _write_seam(
        tmp_path / "tampered",
        (row, *result.stock[1:]),
        result.targets,
        sidecar,
        input_record=stock_record(
            stock_inputs(tmp_path)[1], {"gender_mix": state.table.sha256}
        ),
    )
    with pytest.raises(ValueError, match=r"^" + reason + "$"):
        read_december_stock(
            tmp_path / "tampered",
            keys,
            input_record=stock_record(
                stock_inputs(tmp_path)[1], {"gender_mix": state.table.sha256}
            ),
            gender_declaration=declaration,
        )


def test_T6_single_code_and_confirmed_reader(tmp_path):
    from custodian.tests.test_worldgen_stock import stock_inputs
    from custodian.tests.worldgen.test_month_spells import DEFAULT

    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import CompanyMonths, derive_spells
    from eii_custodian.worldgen.employment.stock import (
        build_december_stock,
        read_december_stock,
    )

    state, declaration = invented_gender(tmp_path / "input")
    state = changed_rows(
        state,
        lambda rows: [
            r.update(invented_weight="1" if r["invented_cat"] == "c1" else "0")
            for r in rows
        ],
    )
    prepared = prepare_gender(state, declaration)
    args = stock_inputs(tmp_path)
    result = build_december_stock(
        *args,
        seed="SYN-seed",
        destination=tmp_path / "out",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
    )
    assert {row["gender"] for row in result.stock} == {"g1"}
    keys = {r["establishment_id"]: r["registration_number"] for r in result.stock}
    with pytest.raises(ValueError, match=r"^GENDER_DECLARATION_REQUIRED$"):
        read_december_stock(
            tmp_path / "out",
            keys,
            input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
        )
    assert (
        read_december_stock(
            tmp_path / "out",
            keys,
            input_record=stock_record(args[1], {"gender_mix": state.table.sha256}),
            gender_declaration=declaration,
        ).stock
        == result.stock
    )
    companies = {
        eid: CompanyMonths("SYN-L-" + eid, "A", None, None, reg)
        for eid, reg in keys.items()
    }
    walk = derive_spells(
        result, companies, DEFAULT, args[4], seed="SYN-seed", gender=prepared
    )
    assert {spell.row["gender"] for spell in walk.spells} == {"g1"}
