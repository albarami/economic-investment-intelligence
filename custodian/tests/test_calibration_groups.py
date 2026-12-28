"""Group confirmation on invented handed bytes; no real word list or inputs."""

from __future__ import annotations

import copy
import hashlib
import json
import traceback
from collections.abc import Callable
from dataclasses import FrozenInstanceError, dataclass, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.worldgen.further_support import declaration_bytes, table_bytes
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import FurtherTable, load_further
from eii_custodian.worldgen.calibration.groups import confirm_groups, read_group_words
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import CalibrationError, CalibrationTable
from eii_custodian.worldgen.isic import IsicReference

PERIOD = "2018"
POPULATION = "fictional_workers"
MOUNTS = frozenset({"fictional_mount"})
ROLE = "fictional_reader"
GRANT = SandboxGrant(MOUNTS, ROLE)
REFERENCE = IsicReference(("A", "B", "C"), {}, {})
COLUMNS = (("act", "activity"), ("grp", "category"), ("n", "whole"))
WORD_COLUMNS = (
    "code",
    "kind",
    "name_en",
    "name_ar",
    "qatari",
    "overlaps",
    "source",
    "reviewed_on",
)


def word_rows() -> list[dict[str, str]]:
    """Invented codes and names only, with the sole permitted rest token."""
    return [
        dict(zip(WORD_COLUMNS, row, strict=True))
        for row in (
            (
                "sentinel_alpha",
                "group",
                "Fictional Alpha",
                "اسم تجريبي أ",
                "yes",
                "",
                "fictional-source",
                "2018-06-01",
            ),
            (
                "sentinel_beta",
                "group",
                "Fictional Beta",
                "اسم تجريبي ب",
                "",
                "",
                "fictional-source",
                "2018-06-01",
            ),
            (
                "other_nationalities",
                "rest",
                "Fictional Remainder",
                "باق تجريبي",
                "",
                "",
                "fictional-source",
                "2018-06-01",
            ),
        )
    ]


def words_bytes(rows=None, columns=WORD_COLUMNS) -> bytes:
    rows = word_rows() if rows is None else rows
    return table_bytes(columns, [[row[name] for name in columns] for row in rows])


@dataclass(frozen=True)
class GroupCase:
    mix: FurtherTable
    first: CalibrationTable
    declaration: bytes
    words: bytes
    mix_bytes: bytes


def group_case(
    rows=(
        ("A", "sentinel_alpha", "40"),
        ("A", "sentinel_beta", "50"),
        ("A", "other_nationalities", "10"),
    ),
    *,
    columns=COLUMNS,
    workforce=None,
    words=None,
) -> GroupCase:
    """Use the real readers and fresh, correct digests for every content plant."""
    mix_bytes = table_bytes([name for name, _kind in columns], rows)
    salary = table_bytes(("amount",), (("7",),))
    tables = {"nationality_mix": mix_bytes, "salary_spread": salary}
    entries = [
        {
            "role": "nationality_mix",
            "file": "fictional_mix.csv",
            "columns": [{"name": n, "kind": k} for n, k in columns],
        },
        {
            "role": "salary_spread",
            "file": "fictional_pay.csv",
            "columns": [{"name": "amount", "kind": "amount"}],
        },
    ]
    declaration = declaration_bytes(
        entries, tables, period=PERIOD, population=POPULATION
    )
    further = load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    if workforce is None:
        workforce = (("1", "A", "s01_09", "60", "7"), ("2", "A", "s10_49", "40", "14"))
    first = load_table(
        table_bytes(
            ("activity", "area", "size_band", "companies"),
            (("A", "national", "s01_09", "1"),),
        ),
        table_bytes(
            (
                "occupation_group",
                "activity",
                "size_band",
                "employees",
                "salary_level_qar",
            ),
            workforce,
        ),
        declaration,
        REFERENCE,
    )
    return GroupCase(
        further.nationality,
        first,
        declaration,
        words_bytes() if words is None else words,
        mix_bytes,
    )


def confirm(case: GroupCase, **changes):
    arguments = dict(
        mix=case.mix,
        first_table=case.first,
        declaration=case.declaration,
        words=case.words,
        tolerance=Fraction(1, 50),
        grant=GRANT,
        period=PERIOD,
        population=POPULATION,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    arguments.update(changes)
    return confirm_groups(**arguments)


def refusal(call: Callable[[], object], code: str) -> CalibrationError:
    """T10: every negative case checks the exact outward code and leak surfaces."""
    error: Exception | None = None
    try:
        call()
    except Exception as caught:
        error = caught
    assert isinstance(error, CalibrationError)
    assert error.args == (code,)
    assert str(error) == code
    assert repr(error) == f"CalibrationError({code!r})"
    assert error.__cause__ is None
    assert error.__context__ is None
    for text in (str(error), repr(error), "".join(traceback.format_exception(error))):
        for secret in (
            "sentinel_alpha",
            "sentinel_beta",
            "Fictional Alpha",
            "fictional_workers",
            "fictional_mix.csv",
            "9876543",
        ):
            assert secret not in text
    return error


def test_T1_result_and_inputs_are_immutable(capsys) -> None:
    case = group_case()
    before = copy.deepcopy(case)
    result = confirm(case)
    assert result.codes == ("other_nationalities", "sentinel_alpha", "sentinel_beta")
    assert result.qatari_code == "sentinel_alpha"
    assert result.activities == ("A",)
    assert result.declaration_sha256 == hashlib.sha256(case.declaration).hexdigest()
    assert result.mix_sha256 == hashlib.sha256(case.mix_bytes).hexdigest()
    assert result.words_sha256 == hashlib.sha256(case.words).hexdigest()
    assert repr(result) == str(result) == "ConfirmedGroups()"
    assert case == before
    with pytest.raises(FrozenInstanceError):
        result.codes = ()
    assert capsys.readouterr() == ("", "")


LIST_FAULTS = (
    "absent",
    "empty",
    "unreadable",
    "wrong_type",
    "header_only",
    "extra_column",
    "missing_column",
    "duplicate_column",
    "short_row",
    "long_row",
    "bad_csv",
    "blank_code",
    "capital_code",
    "spaced_code",
    "long_code",
    "digit_code",
    "duplicate_code",
    "other",
    "international_visitors",
    "invented_code",
    "kind",
    "marked_value",
    "no_marked",
    "two_marked",
    "two_rests",
    "renamed_rest",
    "rest_as_group",
    "rest_marked",
    "rest_overlap_from",
    "rest_overlap_to",
    "unknown_overlap",
    "self_overlap",
    "empty_overlap_part",
    "name_en",
    "name_ar",
    "source",
    "reviewed_on",
)


def broken_words(fault: str):
    rows = word_rows()
    if fault in {
        "absent",
        "empty",
        "unreadable",
        "wrong_type",
        "header_only",
        "bad_csv",
    }:
        return {
            "absent": None,
            "empty": b"",
            "unreadable": b"\xff",
            "wrong_type": "sentinel_alpha",
            "header_only": table_bytes(WORD_COLUMNS, ()),
            "bad_csv": b'code,kind\n"unterminated',
        }[fault]
    if fault in {"extra_column", "missing_column", "duplicate_column"}:
        for row in rows:
            row["extra"] = "fictional"
        columns = {
            "extra_column": (*WORD_COLUMNS, "extra"),
            "missing_column": WORD_COLUMNS[:-1],
            "duplicate_column": (*WORD_COLUMNS, "code"),
        }[fault]
        return words_bytes(rows, columns)
    if fault == "short_row":
        return words_bytes() + b"sentinel_gamma,group\n"
    if fault == "long_row":
        return words_bytes() + b"sentinel_gamma,group,x,x,,,,x,x\n"
    code_faults = {
        "blank_code": "",
        "capital_code": "Sentinel_alpha",
        "spaced_code": " sentinel_alpha",
        "long_code": "s" * 34,
        "digit_code": "0alpha",
        "other": "other",
        "international_visitors": "international_visitors",
        "invented_code": "invented_alpha",
    }
    if fault in code_faults:
        rows[0]["code"] = code_faults[fault]
    elif fault == "duplicate_code":
        rows[1]["code"] = rows[0]["code"]
    elif fault == "kind":
        rows[1]["kind"] = "total"
    elif fault == "marked_value":
        rows[1]["qatari"] = "true"
    elif fault == "no_marked":
        rows[0]["qatari"] = ""
    elif fault == "two_marked":
        rows[1]["qatari"] = "yes"
    elif fault == "two_rests":
        rows.append(dict(rows[2], code="sentinel_gamma"))
    elif fault == "renamed_rest":
        rows[2]["code"] = "sentinel_rest"
    elif fault == "rest_as_group":
        rows[2]["kind"] = "group"
    elif fault == "rest_marked":
        rows[0]["qatari"] = ""
        rows[2]["qatari"] = "yes"
    elif fault == "rest_overlap_from":
        rows[2]["overlaps"] = "sentinel_beta"
    elif fault == "rest_overlap_to":
        rows[1]["overlaps"] = "other_nationalities"
    elif fault == "unknown_overlap":
        rows[0]["overlaps"] = "sentinel_unknown"
    elif fault == "self_overlap":
        rows[0]["overlaps"] = "sentinel_alpha"
    elif fault == "empty_overlap_part":
        rows[0]["overlaps"] = "sentinel_beta;"
    else:
        rows[0][fault] = "   "
    return words_bytes(rows)


@pytest.mark.parametrize("fault", LIST_FAULTS)
def test_T2_word_list_refusals(fault: str) -> None:
    refusal(lambda: read_group_words(broken_words(fault)), "unmapped_category")


def test_T2_list_order_and_hidden_words() -> None:
    result = read_group_words(words_bytes())
    assert repr(result) == str(result) == "GroupWords()"
    assert all(repr(word) == str(word) == "GroupWord()" for word in result.entries)
    with pytest.raises(FrozenInstanceError):
        result.entries = ()
    reversed_words = read_group_words(words_bytes(word_rows()[::-1]))
    assert reversed_words.entries == result.entries
    assert reversed_words.sha256 != result.sha256
    assert (
        read_group_words(words_bytes(columns=WORD_COLUMNS[::-1])) != result
    )  # digest differs


@pytest.mark.parametrize(
    "kind",
    (
        "activity",
        "category",
        "whole",
        "period",
        "size",
        "occupation_group",
        "share",
        "amount",
        "percentile",
        "measure",
    ),
)
def test_T4_extra_dimensions_refuse_before_summing(kind: str) -> None:
    value = {
        "activity": "A",
        "category": "sentinel_alpha",
        "whole": "9876543",
        "period": PERIOD,
        "size": "whole",
        "occupation_group": "1",
        "share": "1",
        "amount": "7",
        "percentile": "p50",
        "measure": "employees",
    }[kind]
    columns = (*COLUMNS, ("extra", kind))
    if kind == "period":
        columns = (*columns, ("another_period", "period"))
    rows = (("A", "sentinel_alpha", "100", value),)
    if kind == "period":
        rows = ((*rows[0], PERIOD),)
    case = group_case(rows, columns=columns)
    refusal(lambda: confirm(case), "unmapped_category")


def test_T4_size_whole_and_parts_with_verified_digest() -> None:
    case = group_case(
        (("A", "sentinel_alpha", "50", "whole"), ("A", "sentinel_alpha", "50", "part")),
        columns=(*COLUMNS, ("sz", "size")),
    )
    assert case.mix.sha256 == hashlib.sha256(case.mix_bytes).hexdigest()
    refusal(lambda: confirm(case), "unmapped_category")


@pytest.mark.parametrize("kind", ("activity", "category", "whole"))
def test_T4_missing_dimension(kind: str) -> None:
    indices = [i for i, (_name, k) in enumerate(COLUMNS) if k != kind]
    case = group_case(
        (tuple(("A", "sentinel_alpha", "100")[i] for i in indices),),
        columns=tuple(COLUMNS[i] for i in indices),
    )
    refusal(lambda: confirm(case), "unmapped_category")


def test_T5_same_code_in_separate_activities() -> None:
    case = group_case(
        (("A", "sentinel_alpha", "100"), ("B", "sentinel_alpha", "50")),
        workforce=(("1", "A", "s01_09", "100", "7"), ("1", "B", "s01_09", "50", "7")),
    )
    assert confirm(case).activities == ("A", "B")


@pytest.mark.parametrize("code", ("sentinel_alpha", "other_nationalities"))
def test_T5_repeated_loaded_cell(code: str) -> None:
    case = group_case()
    # The reader itself refuses duplicates. Simulate a handed loaded value to
    # prove this boundary repeats the check independently of the reader.
    row = next(row for row in case.mix.rows if row["grp"] == code)
    mix = replace(case.mix, rows=(*case.mix.rows, dict(row)))
    refusal(lambda: confirm(case, mix=mix), "one_row_per_cell")


@pytest.mark.parametrize(
    "value",
    (
        None,
        Fraction(3, 100),
        0.02,
        True,
        False,
        -1,
        Fraction(-1, 50),
        Decimal("0.02"),
        "0.02",
        1,
    ),
    ids=(
        "missing",
        "wide",
        "float",
        "true",
        "false",
        "negative_int",
        "negative_fraction",
        "decimal",
        "string",
        "integer",
    ),
)
def test_T7_no_wider_or_inexact_tolerance(value) -> None:
    refusal(lambda: confirm(group_case(), tolerance=value), "MISSING_TOLERANCE")


@pytest.mark.parametrize("tolerance", (Fraction(0), Fraction(1, 100), Fraction(1, 50)))
def test_T7_exact_fraction_within_limit(tolerance: Fraction) -> None:
    assert confirm(group_case(), tolerance=tolerance).activities == ("A",)


@pytest.mark.parametrize(
    "field,value,code",
    (
        ("period", None, "missing_metadata"),
        ("period", "2017", "mismatched_period"),
        ("population", None, "missing_metadata"),
        ("population", "fictional_other", "mismatched_population"),
    ),
)
def test_T8_metadata_present_codes(field, value, code) -> None:
    case = group_case()
    # Loaded values can have missing metadata: the existing selector checker
    # owns the answers, even though a new declaration refuses missing metadata.
    refusal(lambda: confirm(case, mix=replace(case.mix, **{field: value})), code)


@pytest.mark.parametrize("period", (PERIOD, "2017"))
def test_T8_row_period_uses_existing_checker(period: str) -> None:
    case = group_case(
        (("A", "sentinel_alpha", "100", period),),
        columns=(*COLUMNS, ("year", "period")),
    )
    if period == PERIOD:
        assert confirm(case).activities == ("A",)
    else:
        refusal(lambda: confirm(case), "mismatched_period")


def test_T8_conflicting_row_periods() -> None:
    case = group_case(
        (("A", "sentinel_alpha", "40", PERIOD), ("A", "sentinel_beta", "60", "2017")),
        columns=(*COLUMNS, ("year", "period")),
    )
    refusal(lambda: confirm(case), "mismatched_period")


@pytest.mark.parametrize(
    "fault",
    (
        "declaration",
        "mix_digest",
        "first_declaration",
        "declared_mix_digest",
        "file",
        "role",
        "columns",
    ),
)
def test_T9_declaration_and_mix_binding(fault: str) -> None:
    case = group_case()
    changes = {}
    if fault == "declaration":
        changes["declaration"] = case.declaration + b" "
    elif fault == "mix_digest":
        changes["mix"] = replace(
            case.mix, sha256=hashlib.sha256(b"fictional altered").hexdigest()
        )
    elif fault == "first_declaration":
        changes["first_table"] = replace(
            case.first,
            declared_format=replace(
                case.first.declared_format,
                sha256=hashlib.sha256(b"fictional different declaration").hexdigest(),
            ),
        )
    elif fault == "declared_mix_digest":
        raw = json.loads(case.declaration)
        raw["further_tables"][0]["sha256"] = hashlib.sha256(
            b"fictional different mix"
        ).hexdigest()
        data = json.dumps(raw).encode()
        changes.update(
            declaration=data,
            first_table=replace(case.first, declared_format=read_declaration(data)),
        )
    elif fault == "file":
        changes["mix"] = replace(case.mix, file_name="fictional_wrong.csv")
    elif fault == "role":
        changes["mix"] = replace(case.mix, role="salary_spread")
    else:
        changes["mix"] = replace(case.mix, columns=case.mix.columns[::-1])
    refusal(lambda: confirm(case, **changes), "digest")


def test_T10_sanitizes_nested_refusal(capsys) -> None:
    case = group_case()
    malformed = b"{\xff9876543 sentinel_alpha fictional_mix.csv"
    first = replace(
        case.first,
        declared_format=replace(
            case.first.declared_format, sha256=hashlib.sha256(malformed).hexdigest()
        ),
    )
    refusal(
        lambda: confirm(case, first_table=first, declaration=malformed),
        "declared_format_shape",
    )
    assert capsys.readouterr() == ("", "")


def test_grant_precedes_any_input_access() -> None:
    class Untouchable:
        def __getattribute__(self, name):
            pytest.fail("input was inspected before the grant")

    bad = Untouchable()
    refusal(
        lambda: confirm_groups(
            bad,
            bad,
            bad,
            bad,
            bad,
            None,
            period=PERIOD,
            population=POPULATION,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
        ),
        "sandbox_refused",
    )


def test_T2_build_without_words_refuses() -> None:
    refusal(lambda: confirm(group_case(), words=None), "unmapped_category")


def test_T2_optional_rest_and_longest_code() -> None:
    rows = word_rows()[:2]
    rows[0]["code"] = "s" * 33
    case = group_case((("A", "s" * 33, "100"),), words=words_bytes(rows))
    assert confirm(case).codes == ("s" * 33,)


def test_T6_missing_first_activity_has_zero_whole() -> None:
    case = group_case((("B", "sentinel_alpha", "1"),))
    refusal(lambda: confirm(case), "FIT_OUT_OF_TOLERANCE")
    empty = group_case((("B", "sentinel_alpha", "0"),))
    assert confirm(empty).activities == ("B",)


def test_T6_larger_whole_one_employee_beyond_limit() -> None:
    case = group_case(
        (("A", "sentinel_alpha", "2551"),),
        workforce=(("1", "A", "s01_09", "2500", "7"),),
    )
    refusal(lambda: confirm(case), "FIT_OUT_OF_TOLERANCE")


def test_T7_tighter_fraction_is_applied() -> None:
    case = group_case((("A", "sentinel_alpha", "102"),))
    assert confirm(case).activities == ("A",)
    refusal(lambda: confirm(case, tolerance=Fraction(1, 100)), "FIT_OUT_OF_TOLERANCE")
    refusal(lambda: confirm(case, tolerance=Fraction(0)), "FIT_OUT_OF_TOLERANCE")


def test_T9_missing_declared_mix() -> None:
    case = group_case()
    raw = json.loads(case.declaration)
    raw["further_tables"] = []
    declaration = json.dumps(raw).encode()
    first = replace(case.first, declared_format=read_declaration(declaration))
    refusal(lambda: confirm(case, first_table=first, declaration=declaration), "digest")


@given(
    total=st.integers(min_value=1, max_value=10**12),
    row_order=st.permutations((0, 1, 2)),
    column_order=st.permutations((0, 1, 2)),
    word_order=st.permutations((0, 1, 2)),
)
def test_T11_permutations_and_outside_limit(
    total, row_order, column_order, word_order
) -> None:
    counts = (total // 3, total // 3, total - 2 * (total // 3))
    rows = tuple(
        ("A", code, str(n))
        for code, n in zip(
            ("sentinel_alpha", "sentinel_beta", "other_nationalities"),
            counts,
            strict=True,
        )
    )
    workforce = (("1", "A", "s01_09", str(total), "7"),)
    base = confirm(group_case(rows, workforce=workforce))
    shuffled = tuple(tuple(rows[i][j] for j in column_order) for i in row_order)
    case = group_case(
        shuffled,
        columns=tuple(COLUMNS[j] for j in column_order),
        workforce=workforce,
        words=words_bytes([word_rows()[i] for i in word_order]),
    )
    got = confirm(case)
    assert (got.codes, got.qatari_code, got.activities) == (
        base.codes,
        base.qatari_code,
        base.activities,
    )
    excess = total // 50 + 1
    altered = (("A", "sentinel_alpha", str(counts[0] + excess)), *rows[1:])
    refusal(
        lambda: confirm(group_case(altered, workforce=workforce)),
        "FIT_OUT_OF_TOLERANCE",
    )
