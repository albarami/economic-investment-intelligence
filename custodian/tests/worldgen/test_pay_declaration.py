"""Invented pay declarations only; the accepted form confirms no real table."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import FrozenInstanceError, asdict, replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from custodian.tests.test_worldgen_wages_guards import fixture
from custodian.tests.worldgen.test_input_record import build as build_record
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration import declared as declared_reader
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import FurtherTable
from eii_custodian.worldgen.calibration.values import CalibrationError, ColumnDecl
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import CALIBRATION_ROLES
from eii_custodian.worldgen.wages import reference
from eii_custodian.worldgen.wages.levels import PayFormat, spread_series
from eii_custodian.worldgen.wages.pay_declaration import (
    ConfirmationRecord,
    PayDeclaration,
    check_pay_declaration,
)

BASE = {"min_companies": 2, "min_employees": 3, "salary_rounding_unit": "7"}
BUILD_DATE = date(2026, 12, 30)
DATE = "2026-12-30"
KEY = "invented-pay-confirmation"
ROLE = "build_observer"
WORDS = {
    "percentile_method": "as_tabulated",
    "net_meaning": "monthly_basic_plus_allowances_plus_overtime_minus_deductions",
    "absent_group_rule": "refuse",
}
WIDER = "nearest_wider_group_assumed"
REQUIRED = "PAY_DECLARATION_REQUIRED"
INVALID = "PAY_DECLARATION_INVALID"

# The paper's complete table, in its order, without a real confirmation record.
CASES = (
    ("whole", None),
    ("block_missing", REQUIRED),
    ("percentile_missing", REQUIRED),
    ("meaning_missing", REQUIRED),
    ("rule_missing", REQUIRED),
    ("percentile_unknown", INVALID),
    ("meaning_unknown", INVALID),
    ("rule_unknown", INVALID),
    ("rule_wider", None),
    ("rule_wider_unmatched", INVALID),
    ("block_extra", INVALID),
    ("field_extra", INVALID),
    ("confirmation_extra", INVALID),
    ("confirmation_missing", INVALID),
    ("role_missing", INVALID),
    ("role_name", INVALID),
    ("date_missing", INVALID),
    ("date_future", INVALID),
    ("date_invalid", INVALID),
    ("record_missing", INVALID),
    ("record_unknown", INVALID),
    ("block_null", INVALID),
    ("field_null", INVALID),
    ("confirmation_null", INVALID),
    ("field_twice", "declared_format_shape"),
)


def whole():
    return {
        field: {
            "value": word,
            "confirmed_by": {"role": ROLE, "date": DATE, "record": KEY},
        }
        for field, word in WORDS.items()
    }


def encoded(block):
    return json.dumps({**BASE, "pay_declaration": block}).encode()


def records(**words):
    return (ConfirmationRecord(KEY, ROLE, DATE, {**WORDS, **words}),)


def assert_refusal(call, code, exception=WorldRefusal):
    with pytest.raises(Exception) as caught:
        call()
    assert type(caught.value) is exception
    assert str(caught.value) == code
    assert caught.value.args == (code,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def case_input(name):
    block = whole()
    index = records()
    meaning = block["net_meaning"]
    confirmation = meaning["confirmed_by"]
    if name == "block_missing":
        return json.dumps(BASE).encode(), index
    if name in ("percentile_missing", "meaning_missing", "rule_missing"):
        del block[
            dict(
                percentile_missing="percentile_method",
                meaning_missing="net_meaning",
                rule_missing="absent_group_rule",
            )[name]
        ]
    elif name in ("percentile_unknown", "meaning_unknown", "rule_unknown"):
        field, word = {
            "percentile_unknown": ("percentile_method", "invented_method"),
            "meaning_unknown": ("net_meaning", "invented_meaning"),
            "rule_unknown": ("absent_group_rule", "invented_fallback"),
        }[name]
        block[field]["value"] = word
    elif name in ("rule_wider", "rule_wider_unmatched"):
        block["absent_group_rule"]["value"] = WIDER
        if name == "rule_wider":
            index = records(absent_group_rule=WIDER)
    elif name == "block_extra":
        block["invented_extra"] = "invented"
    elif name == "field_extra":
        meaning["invented_extra"] = "invented"
    elif name == "confirmation_extra":
        confirmation["invented_extra"] = "invented"
    elif name == "confirmation_missing":
        del meaning["confirmed_by"]
    elif name in ("role_missing", "date_missing", "record_missing"):
        del confirmation[name.removesuffix("_missing")]
    elif name in ("role_name", "date_future", "date_invalid", "record_unknown"):
        field, word = {
            "role_name": ("role", "invented_person"),
            "date_future": ("date", "2026-12-31"),
            "date_invalid": ("date", "2026-02-30"),
            "record_unknown": ("record", "invented-unknown"),
        }[name]
        confirmation[field] = word
    elif name == "block_null":
        block = None
    elif name == "field_null":
        block["net_meaning"] = None
    elif name == "confirmation_null":
        meaning["confirmed_by"] = None
    data = encoded(block)
    if name == "field_twice":
        data = data.replace(
            b'"percentile_method":',
            b'"percentile_method": null, "percentile_method":',
            1,
        )
    return data, index


@pytest.mark.parametrize("name,code", CASES, ids=[name for name, _ in CASES])
def test_paper_cases(name, code):
    data, index = case_input(name)
    if code == "declared_format_shape":
        assert_refusal(lambda: read_declaration(data), code, CalibrationError)
        return
    declared = read_declaration(data)
    if code:
        assert_refusal(lambda: check_pay_declaration(declared, index, BUILD_DATE), code)
    else:
        result = check_pay_declaration(declared, index, BUILD_DATE)
        expected = (
            {**WORDS, "absent_group_rule": WIDER} if name == "rule_wider" else WORDS
        )
        assert result == PayDeclaration(**expected)
        with pytest.raises(FrozenInstanceError):
            result.net_meaning = "invented"


def test_absence_before_wrong_present_field():
    block = whole()
    del block["absent_group_rule"]
    block["percentile_method"] = None
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), records(), BUILD_DATE
        ),
        REQUIRED,
    )


@pytest.mark.parametrize(
    "block", [None, [], [None, {"invented": [1]}], "invented", 1, True]
)
def test_reader_carries_wrong_block_without_judging(block):
    declared = read_declaration(encoded(block))
    assert json.loads(declared.pay_declaration) == block
    assert_refusal(
        lambda: check_pay_declaration(declared, records(), BUILD_DATE), INVALID
    )


def test_reader_carries_hidden_immutable_block():
    block = whole()
    declared = read_declaration(encoded(block))
    assert json.loads(declared.pay_declaration) == block
    assert str(declared) == repr(declared) == "DeclaredFormat()"
    with pytest.raises(FrozenInstanceError):
        declared.pay_declaration = None
    absent = read_declaration(json.dumps(BASE).encode())
    null = read_declaration(encoded(None))
    assert absent.pay_declaration is None
    assert null.pay_declaration == "null"
    assert absent != null


def test_a_declaration_with_the_block_is_copied_hashed_and_digested():
    declared = read_declaration(encoded(whole()))
    assert deepcopy(declared) == declared
    assert hash(declared) == hash(read_declaration(encoded(whole())))
    assert asdict(declared)["pay_declaration"] == declared.pay_declaration
    assert reference._digest(declared) != reference._digest(
        replace(declared, pay_declaration=None)
    )


def test_a_whole_pay_reference_is_built_and_read_with_the_block(tmp_path):
    inputs = fixture(tmp_path)
    inputs["declared"] = replace(
        inputs["declared"],
        pay_declaration=read_declaration(encoded(whole())).pay_declaration,
    )
    built = reference.build_reference(**inputs)
    folder = inputs.pop("destination")
    inputs.pop("seed")
    assert reference.read_reference(folder, **inputs) == built


@pytest.mark.parametrize(
    "data",
    [
        b"not JSON",
        b"\xff",
        b"[]",
        b'{"pay_declaration":null,"pay_declaration":null}',
        encoded(whole()).replace(b'"role":', b'"role":null,"role":', 1),
        encoded(whole()).replace(b'"value":', b'"value":null,"value":', 1),
    ],
)
def test_reader_malformed_or_duplicate(data):
    assert_refusal(
        lambda: read_declaration(data), "declared_format_shape", CalibrationError
    )


def test_reader_unknown_top_field():
    data = json.dumps(
        {**BASE, "pay_declaration": whole(), "invented_extra": None}
    ).encode()
    assert_refusal(
        lambda: read_declaration(data), "declared_format_shape", CalibrationError
    )


def test_reader_carries_deep_json_without_judging():
    prefix = json.dumps(BASE).encode()[:-1] + b', "pay_declaration": '
    data = prefix + b"[" * 600 + b"null" + b"]" * 600 + b"}"
    declared = read_declaration(data)
    value = json.loads(declared.pay_declaration)
    for _ in range(600):
        assert isinstance(value, list)
        (value,) = value
    assert value is None
    assert_refusal(
        lambda: check_pay_declaration(declared, records(), BUILD_DATE), INVALID
    )


def test_a_block_too_deep_to_write_back_refuses_by_its_code(monkeypatch):
    data = encoded(whole())

    def too_deep(*_args, **_kwargs):
        raise RecursionError("invented detail of a word")

    monkeypatch.setattr(declared_reader.json, "dumps", too_deep)
    assert_refusal(
        lambda: read_declaration(data), "declared_format_shape", CalibrationError
    )


@pytest.mark.parametrize(
    "value",
    [
        "".join(("2026", "1230")),
        "2026-1-01",
        "2026-12-30T00:00:00",
        "\uff12\uff10\uff12\uff16-\uff11\uff12-\uff13\uff10",
        "2026-12-30\n",
        "",
        None,
        [],
        1,
    ],
)
def test_date_exact_form(value):
    block = whole()
    block["net_meaning"]["confirmed_by"]["date"] = value
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), records(), BUILD_DATE
        ),
        INVALID,
    )


def test_build_date_injected():
    declared = read_declaration(encoded(whole()))
    assert check_pay_declaration(declared, records(), BUILD_DATE)
    assert_refusal(
        lambda: check_pay_declaration(declared, records(), date(2026, 12, 29)), INVALID
    )


def test_build_date_wrong_type():
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(whole())), records(), DATE
        ),
        INVALID,
    )


@pytest.mark.parametrize("key", ["", None, [], 1])
def test_confirmation_record_key_wrong_type_or_empty(key):
    block = whole()
    block["net_meaning"]["confirmed_by"]["record"] = key
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), records(), BUILD_DATE
        ),
        INVALID,
    )


def test_index_record_wrong_type():
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(whole())), (None,), BUILD_DATE
        ),
        INVALID,
    )


def test_index_record_key_wrong_type():
    index = (replace(records()[0], key=[]),)
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(whole())), index, BUILD_DATE
        ),
        INVALID,
    )


@pytest.mark.parametrize(
    "part,value",
    [
        ("role", "invented_person"),
        ("date", "2026-12-31"),
        ("date", "".join(("2026", "1230"))),
        ("date", "2026-02-30"),
    ],
)
def test_matching_record_does_not_admit_bad_role_or_date(part, value):
    block = whole()
    for field in block.values():
        field["confirmed_by"][part] = value
    index = (replace(records()[0], **{part: value}),)
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), index, BUILD_DATE
        ),
        INVALID,
    )


def test_field_value_missing():
    block = whole()
    del block["net_meaning"]["value"]
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), records(), BUILD_DATE
        ),
        INVALID,
    )


@pytest.mark.parametrize("field", tuple(WORDS))
def test_matching_record_does_not_admit_unknown_word(field):
    block = whole()
    block[field]["value"] = "invented_unknown"
    index = records(**{field: "invented_unknown"})
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(block)), index, BUILD_DATE
        ),
        INVALID,
    )


def test_duplicate_record_keys():
    declared = read_declaration(encoded(whole()))
    assert_refusal(
        lambda: check_pay_declaration(declared, records() + records(), BUILD_DATE),
        INVALID,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"role": "build_advisor"},
        {"date": "2026-12-29"},
        {"key": "invented-other"},
        {"key": ""},
        {"words": {}},
    ],
)
def test_record_must_match_every_part(change):
    index = (replace(records()[0], **change),)
    assert_refusal(
        lambda: check_pay_declaration(
            read_declaration(encoded(whole())), index, BUILD_DATE
        ),
        INVALID,
    )


def test_record_frozen_and_detached():
    words = dict(WORDS)
    record = ConfirmationRecord(KEY, ROLE, DATE, words)
    words.clear()
    assert record.words == WORDS
    with pytest.raises(TypeError):
        record.words["net_meaning"] = "invented"
    with pytest.raises(FrozenInstanceError):
        record.key = "invented"
    assert KEY not in repr(record)


def test_advisor_and_separate_records():
    block = whole()
    index = []
    for field, word in WORDS.items():
        key = "invented-" + field
        block[field]["confirmed_by"] = {
            "role": "build_advisor",
            "date": DATE,
            "record": key,
        }
        index.append(ConfirmationRecord(key, "build_advisor", DATE, {field: word}))
    assert check_pay_declaration(
        read_declaration(encoded(block)), index, BUILD_DATE
    ) == PayDeclaration(**WORDS)


def test_wider_word_does_not_supply_absent_group():
    data, index = case_input("rule_wider")
    assert (
        check_pay_declaration(
            read_declaration(data), index, BUILD_DATE
        ).absent_group_rule
        == WIDER
    )
    kinds = ("occupation_group", "activity", "size", "measure", "percentile", "amount")
    table = FurtherTable(
        "salary_spread",
        "SYN-spread.csv",
        "a" * 64,
        tuple(ColumnDecl(k, k) for k in kinds),
        (),
        "2025-12",
        "covered_private",
    )
    spec = PayFormat(
        Decimal("0.01"),
        "QAR/month",
        ("p10", "p90"),
        {
            "SYN-micro": "micro",
            "SYN-small": "small",
            "SYN-middle": "medium",
            "SYN-large": "large",
        },
    )
    assert_refusal(
        lambda: spread_series(table, spec, {("SYN-occ", "SYN-act", "1-9")}),
        "PAY_SPREAD_UNAVAILABLE",
    )


def test_exact_byte_digest_and_old_stock_refusal(monkeypatch, tmp_path):
    old_bytes = json.dumps(BASE).encode()
    new_bytes = encoded(whole())
    old = read_declaration(old_bytes)
    new = read_declaration(new_bytes)
    assert old.sha256 == hashlib.sha256(old_bytes).hexdigest()
    assert new.sha256 == hashlib.sha256(new_bytes).hexdigest()
    assert old.sha256 != new.sha256
    # The record of the stock holds the sum of the old declaration, and it alone.
    record = build_record(
        calibration_set=tuple(
            (role, ("/calibration/declaration", old.sha256))
            if role == "declaration"
            else (role, "absent")
            for role in sorted(CALIBRATION_ROLES)
        ),
        groups="absent",
    )
    monkeypatch.setattr(
        reference, "read_december_stock", lambda *_, **__: SimpleNamespace()
    )
    assert_refusal(
        lambda: reference._prepare(
            stock_folder=tmp_path,
            register_keys={},
            input_record=record,
            employers=(),
            policy=None,
            further=None,
            declared=new,
            confirmation_records=records(),
            build_date=BUILD_DATE,
            pay_format=None,
            fit=None,
            offers=(),
            mean_admissions=(),
            pay_map=None,
            grant=None,
            needed_mounts=frozenset(),
            needed_role="invented",
        ),
        "PAY_DECLARED_FORMAT",
    )


JSON_VALUES = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(),
    lambda children: (
        st.lists(children, max_size=4)
        | st.dictionaries(st.text(), children, max_size=4)
    ),
    max_leaves=15,
)


@given(value=JSON_VALUES, site=st.sampled_from(("block", "field", "confirmation")))
@example(value=whole(), site="block")
@example(value=whole()["net_meaning"], site="field")
@example(value=whole()["net_meaning"]["confirmed_by"], site="confirmation")
def test_drawn_json_only_passes_whole_form(value, site):
    block = deepcopy(whole())
    if site == "block":
        block = value
    elif site == "field":
        block["net_meaning"] = value
    else:
        block["net_meaning"]["confirmed_by"] = value
    valid = (
        value
        == {
            "block": whole(),
            "field": whole()["net_meaning"],
            "confirmation": whole()["net_meaning"]["confirmed_by"],
        }[site]
    )
    missing = (
        site == "block" and isinstance(value, dict) and not set(WORDS) <= value.keys()
    )
    declared = read_declaration(encoded(block))
    if valid:
        assert check_pay_declaration(declared, records(), BUILD_DATE) == PayDeclaration(
            **WORDS
        )
    else:
        assert_refusal(
            lambda: check_pay_declaration(declared, records(), BUILD_DATE),
            REQUIRED if missing else INVALID,
        )
