"""One-run bindings and their limits, using invented evidence only."""

from dataclasses import fields, replace
from fractions import Fraction
from types import SimpleNamespace

import pytest
from custodian.tests.test_calibration_fit import pay_evidence
from custodian.tests.test_worldgen_wages_guards import fixture
from custodian.tests.worldgen.fit_people_support import _source
from custodian.tests.worldgen.test_fit_inputs import (
    OTHER_STOCK_HASH,
    _assembled,
    _complete_run,
    _further,
    _nationality,
    _pay,
    _pay_check,
    _public_rows,
    _record,
    _register,
    _run,
    _selection,
    _stock,
)
from custodian.tests.worldgen.test_input_record import build as build_record
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.fit import CalibrationFitError
from eii_custodian.worldgen.input_record import CALIBRATION_ROLES
from eii_custodian.worldgen.wages.reference import private_inputs_digest


def _refused(code="FIT_INPUT", **change):
    with pytest.raises(CalibrationFitError, match=f"^{code}$") as caught:
        _assembled(**change)
    error = caught.value
    assert error.args == (code,)
    assert str(error) == code
    assert repr(error) == f"CalibrationFitError({code!r})"
    assert error.__cause__ is None
    assert error.__context__ is None


def _pay_hash(**change):
    pay = _pay()
    pay.metadata["input_hashes"].update(change)
    return pay


def _whole(**change):
    """Parts of the complete run, from which a pay is judged."""
    return {**_complete_run(), **change}


@pytest.mark.parametrize("without", [(), ("stock",)], ids=["complete", "without-stock"])
def test_pay_private_parts(without):
    run = _whole(**dict.fromkeys(without))
    assembling.fit_inputs(**run)
    run["pay"].metadata["input_hashes"]["private_inputs"] = OTHER_STOCK_HASH
    _refused(**run)
    del run["pay"].metadata["input_hashes"]["private_inputs"]
    _refused(**run)


@pytest.mark.parametrize("part", ["declared", "pay_format", "pay_map"])
def test_each_private_part_is_held_to_the_pay(part):
    run = _complete_run()
    other = {
        "declared": replace(run["declared"], min_companies=2),
        "pay_format": replace(run["pay_format"], percentiles=("p10", "p90")),
        "pay_map": None,
    }
    _refused(**{**run, part: other[part]})


def test_the_record_is_asked_also_where_no_pay_is_judged():
    """Without a declaration no pay is judged; the table still needs the record."""
    assert _assembled().pay is None
    _refused(input_record=None)
    # Without the stock, which would refuse another record by its identity first.
    assert _assembled(stock=None).pay is None
    _refused(input_record=_record("0" * 64), stock=None)
    identity = _record().build_identity_sha256
    _refused(input_record=SimpleNamespace(build_identity_sha256=identity))


def test_a_stock_of_another_record_is_refused():
    run = _complete_run()
    run["stock"].sidecar["input_record"] = {"build_identity_sha256": "0" * 64}
    _refused(**run)
    del run["stock"].sidecar["input_record"]
    _refused(**run)


def test_a_record_without_the_salary_table_is_refused():
    files = tuple((role, "absent") for role in sorted(CALIBRATION_ROLES))
    record = build_record(calibration_set=files, groups="absent")
    _refused(input_record=record, stock=None)


def test_pay_writer_agrees_on_rows_columns_and_digest(tmp_path):
    evidence = pay_evidence(tmp_path)
    inputs = fixture(tmp_path / "again")
    names = ("input_record", "declared", "pay_format", "pay_map")
    handed = {name: inputs[name] for name in names}
    salary = evidence.further.salary
    for table in (salary, replace(salary, rows=salary.rows[::-1])):
        assembling.fit_inputs(
            pay=evidence.pay, further=replace(evidence.further, salary=table), **handed
        )
    for table in (
        replace(salary, sha256=OTHER_STOCK_HASH),
        replace(salary, rows=salary.rows[:-1]),
        replace(salary, columns=salary.columns[::-1]),
    ):
        _refused(
            pay=evidence.pay,
            further=replace(evidence.further, salary=table),
            stock=None,
            selection=None,
            **handed,
        )


@pytest.mark.parametrize(
    "field, value",
    [("source_id", "syn_other"), ("period", "2024"), ("sha256", OTHER_STOCK_HASH)],
)
@pytest.mark.parametrize("nested", [False, True], ids=["row", "chain"])
def test_resident_source(field, value, nested):
    rows = list(_public_rows())
    if nested:
        rows[-1]["source"] = _source(**{field: value})
    else:
        for row in rows:
            del row["source"]
        rows[-1][field] = value
    _refused(public_rows=rows)


def test_source_checked_even_when_people_are_missing():
    _refused(public_rows=[{"source": "3141"}], people=None)


def test_wrong_people_source():
    _refused(people_source=_lookalike(_source()))


def test_rows_keep_flat_identity_after_removing_chain():
    rows = list(_public_rows())
    expected = tuple(
        {key: value for key, value in row.items() if key != "source"} for row in rows
    )
    assert _assembled(public_rows=rows).people.population_rows == expected
    assert _assembled(public_rows=expected).people.population_rows == expected
    rows[-1]["period"] = "2024"
    _refused(public_rows=rows)


def test_no_row_source_is_not_a_mismatch():
    rows = ({"period": "2024"},)
    result = _assembled(public_rows=rows)
    assert result.people.population_rows == rows
    assert _assembled(people_source=None).people is None


def test_public_pair_cannot_claim_a_finer_split_than_its_anchor():
    selection = _nationality("syn_group")
    (pair,) = selection.checks
    split = replace(pair, public=replace(pair.public, group=pair.private.group))
    _refused(
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION",
        selection=replace(selection, checks=(split,)),
    )


@pytest.mark.parametrize("anchored", ["none", "another fine group"])
def test_public_pair_of_a_group_that_no_anchor_holds(anchored):
    selection = _nationality("syn_group")
    (pair,) = selection.checks
    split = replace(pair, public=replace(pair.public, group="syn_group"))
    held = () if anchored == "none" else (replace(pair.public, group="syn_other"),)
    _refused(
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION",
        selection=replace(selection, anchors=held, checks=(split,)),
    )


def test_public_pair_of_a_fine_group_that_its_source_holds():
    selection = _nationality("syn_group")
    (pair,) = selection.checks
    mixed = replace(pair.public, group="syn_group")
    fine = replace(mixed, consumer="nationality_share")
    kept = replace(selection, anchors=(fine,), checks=(replace(pair, public=fine),))
    assert _assembled(selection=kept).matches == ()
    # The consumer of the private table beside a public source: nobody writes that.
    _refused(
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION",
        selection=replace(kept, anchors=(mixed,)),
    )


def test_finer_private_detail_does_not_split_the_public_pair():
    further = _further(
        nat_rows=(
            {"act": "A", "grp": "qatari", "n": "2"},
            {"act": "A", "grp": "syn_group", "n": "2"},
        )
    )
    result = _assembled(selection=_nationality("qatari"), further=further)
    assert result.further is further


def test_public_row_subdivision():
    _refused(
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION",
        public_rows=[{"nationality_group": "syn_group", "share": "3141"}],
    )


@pytest.mark.parametrize("bad", ["A" * 64, "g" * 64, "a" * 63, "a" * 65, None])
def test_equal_invalid_digests(bad):
    _refused(stock=_stock(stock_hash=bad), pay=_pay(bad))


@given(st.binary(min_size=32, max_size=32), st.integers(0, 63), st.characters())
def test_digest_alphabet(raw, position, char):
    digest = raw.hex()
    assert assembling._digest(digest) == digest
    changed = digest[:position] + char + digest[position + 1 :]
    if char in "0123456789abcdef":
        assert assembling._digest(changed) == changed
    else:
        with pytest.raises(CalibrationFitError, match=r"^FIT_INPUT$"):
            assembling._digest(changed)


def _lookalike(original):
    return SimpleNamespace(
        **{f.name: getattr(original, f.name) for f in fields(original)}
    )


@pytest.mark.parametrize(
    "name", ["selection", "further", "stock", "register", "pay", "people"]
)
def test_wrong_result_type(name):
    _refused(**{name: _lookalike(_run()[name])})


def test_wrong_rows_type():
    _refused(public_rows=iter(_public_rows()))


def test_wrong_row_type():
    class RowLike:
        def __iter__(self):
            return iter(())

        get = {}.get
        items = {}.items

    _refused(public_rows=[RowLike()])


@pytest.mark.parametrize("side", ["public", "private"])
def test_source_priority(side):
    pair = _pay_check()
    wrong = replace(getattr(pair, side), origin="syn_wrong")
    _refused(
        "FIT_SOURCE_PRIORITY", selection=_selection((replace(pair, **{side: wrong}),))
    )


def test_targets_digest():
    _refused(pay=_pay_hash(targets=OTHER_STOCK_HASH))


def test_nationality_digest():
    further = _further()
    other = replace(further.nationality, sha256=OTHER_STOCK_HASH)
    _refused(
        selection=_nationality("qatari"), further=replace(further, nationality=other)
    )


def test_frame_digest():
    _refused(register=replace(_register(), frame_hash=OTHER_STOCK_HASH))


@pytest.mark.parametrize(
    "name", ["pin", "pub_register_company", "activity_map", "frame"]
)
def test_register_hash(name):
    stock = _stock()
    stock.sidecar["input_hashes"][name] = OTHER_STOCK_HASH
    _refused(stock=stock)


@pytest.mark.parametrize(
    "key, code",
    [
        ("person_id", "FIT_RECORD_JOIN_FORBIDDEN"),
        ("sex", "PUBLIC_SEX_JOIN_FORBIDDEN"),
    ],
)
def test_private_refusals(key, code):
    _refused(code, public_rows=[{key: "3141"}])


def test_non_mapping_pay_hashes():
    pay = _pay()
    hashes = pay.metadata["input_hashes"]
    _refused(
        pay=replace(pay, metadata={"input_hashes": SimpleNamespace(get=hashes.get)})
    )


def test_non_mapping_stock_tables():
    stock = _stock()
    stock.sidecar["tables"] = SimpleNamespace(get=stock.sidecar["tables"].get)
    _refused(stock=stock)


def test_non_mapping_stock_hashes():
    stock = _stock()
    stock.sidecar["input_hashes"] = SimpleNamespace(
        get=stock.sidecar["input_hashes"].get
    )
    _refused(stock=stock)


def test_stock_digest():
    _refused(pay=_pay(OTHER_STOCK_HASH))


def test_salary_digest_alone():
    _refused(
        selection=_selection((_pay_check(),)),
        further=_further(salary_hash="0" * 64),
        pay=None,
    )


def test_missing_private_chain():
    pair = _pay_check()
    _refused(
        selection=_selection(
            (replace(pair, private=replace(pair.private, chain=None)),)
        )
    )


def test_wrong_check():
    _refused(selection=_selection((_lookalike(_pay_check()),)))


@pytest.mark.parametrize("side", ["public", "private"])
def test_wrong_anchor(side):
    pair = _pay_check()
    wrong = _lookalike(getattr(pair, side))
    _refused(selection=_selection((replace(pair, **{side: wrong}),)))


def test_disagreeing_groups():
    _refused(
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION", selection=_nationality("syn_group")
    )


def _second_run():
    other = _complete_run()
    register = other["register"]
    register.hashes["pin"] = "7" * 64
    stock = other["stock"]
    stock.sidecar["input_hashes"]["pin"] = register.hashes["pin"]
    stock.sidecar["tables"][assembling.STOCK_TABLE] = OTHER_STOCK_HASH
    stock.sidecar["tables"][assembling.TARGET_TABLE] = "8" * 64
    other["stock"] = replace(
        stock,
        stock=tuple({**row, "nationality_group": "syn_b"} for row in stock.stock),
        targets=tuple({**row, "salary_target_qar": "3171"} for row in stock.targets),
    )
    further = other["further"]
    salary = replace(
        further.salary,
        sha256="0" * 64,
        rows=tuple({**row, "pay": "3171"} for row in further.salary.rows),
    )
    other["further"] = replace(further, salary=salary)
    selection = other["selection"]
    checks = tuple(
        replace(
            pair,
            private=replace(
                pair.private,
                value=Fraction(3171)
                if pair.private.activity == "A"
                else pair.private.value,
                chain=replace(pair.private.chain, sha256=salary.sha256),
            ),
        )
        for pair in selection.checks
    )
    other["selection"] = replace(selection, checks=checks)
    record = other["input_record"] = _record(salary.sha256)
    stock.sidecar["input_record"] = {
        "build_identity_sha256": record.build_identity_sha256
    }
    pay = other["pay"]
    pay.metadata["input_hashes"].update(
        stock=OTHER_STOCK_HASH,
        targets="8" * 64,
        private_inputs=private_inputs_digest(
            record,
            declared=other["declared"],
            pay_format=other["pay_format"],
            salary=salary,
            pay_map=other["pay_map"],
        ),
    )
    for row in pay.reference:
        row.update(reference_net_qar="3171", reference_basic_qar="3171")
    source = _source(sha256="9" * 64)
    people = other["people"]
    other["people"] = replace(
        people,
        counts=tuple(replace(cell, people=cell.people * 2) for cell in people.counts),
    )
    other["people_source"] = source
    other["public_rows"] = tuple(
        {**row, "value": row["value"] * 2, "source": source}
        for row in other["public_rows"]
    )
    return other


GROUPS = {
    "selection with further": ("selection", "further"),
    "stock": ("stock",),
    "input record": ("input_record",),
    "register": ("register",),
    "pay": (
        "pay",
        "employers",
        "policy",
        "pay_format",
        "spec",
        "admissions",
        "declared",
        "pay_map",
    ),
    "people with rows": (
        "people",
        "public_rows",
        "people_source",
        "zone_rows",
        "declarations",
    ),
}
INDISTINGUISHABLE = ("people with rows",)


@pytest.mark.parametrize("group", GROUPS)
def test_exchange(group):
    first, second = _complete_run(), _second_run()
    for run in first, second:
        result = assembling.fit_inputs(**run)
        assert fit.pay_outcomes(result.pay) == {"SPREAD": "PASS", "MEANS": "PASS"}
        assert fit.people_outcomes(result.people) == {"F1": "PASS", "F2": "PASS"}
    for base, donor in ((first, second), (second, first)):
        exchanged = {**base, **{key: donor[key] for key in GROUPS[group]}}
        if group in INDISTINGUISHABLE:
            assert assembling.fit_inputs(**exchanged).people.table is donor["people"]
        else:
            _refused(**exchanged)


def test_exchange_limits_documented():
    prefix = "Indistinguishable whole-group exchanges: "
    lines = [
        line for line in assembling.__doc__.splitlines() if line.startswith(prefix)
    ]
    assert lines == [prefix + ", ".join(INDISTINGUISHABLE) + "."]
