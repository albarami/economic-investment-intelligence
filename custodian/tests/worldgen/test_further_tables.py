"""S4-T11 further tables on the common reader: handed bytes, one rule, no cell shown."""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import inspect
import re
from collections.abc import Callable, Mapping
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.worldgen.further_support import (
    NOT_HANDED_SHA256,
    PERIOD,
    POPULATION,
    Recorded,
    declaration_bytes,
    table_bytes,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration import (
    further,
    lineage,
    private_detail,
    relations,
    sandbox,
    selection,
)
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import (
    CategoryMap,
    SelectionRequest,
    select_calibration,
)
from eii_custodian.worldgen.calibration.values import CalibrationError, DeclaredFormat
from eii_custodian.worldgen.employment.constants import (
    AMOUNT_FRACTION_DIGITS,
    AMOUNT_INTEGER_DIGITS,
    WHOLE_NUMBER_DIGITS,
)
from eii_custodian.worldgen.isic import IsicReference

ACTIVITY = "sentinel_act"
REFERENCE = IsicReference(sections=(ACTIVITY,), section_of_division={}, classes={})
MOUNTS = frozenset({"calibration_mount"})
ROLE = "invented_reader"
GRANT = SandboxGrant(mounts=MOUNTS, role=ROLE)
REQUIRED = ("nationality_mix", "salary_spread")
GENDER = "gender_mix"
ALL = (*REQUIRED, GENDER)
NAT = (("act", "activity"), ("grp", "category"), ("n", "whole"))
SHARE_NAT = (*NAT, ("part", "share"))
PAY = (
    ("act", "activity"),
    ("occ", "occupation_group"),
    ("sz", "size"),
    ("basis", "measure"),
    ("pct", "percentile"),
    ("pay", "amount"),
)
COLUMNS = {
    "nationality_mix": NAT,
    "salary_spread": PAY,
    GENDER: (
        ("occ", "occupation_group"),
        ("act", "activity"),
        ("grp", "category"),
        ("n", "whole"),
    ),
}
FILES = {
    "nationality_mix": "sentinel_mix.csv",
    "salary_spread": "sentinel_spread.csv",
    GENDER: "sentinel_gender.csv",
}
ROWS = {
    "nationality_mix": (ACTIVITY, "sentinel_alpha", "4187"),
    "salary_spread": (ACTIVITY, "7", "sentinel_size", "basic", "p47", "91.25"),
    GENDER: ("6", ACTIVITY, "sentinel_gamma", "9743"),
}
# Every word that a table, a header, a file name or a handed value plants.
CELLS = (
    *(cell for row in ROWS.values() for cell in row),
    "sentinel_extra",
    "sentinel_cell",
    "sentinel_name",
    "sentinel_count",
    "sentinel_role",
    "sentinel_target",
    *FILES.values(),
)
BOM = b"\xef\xbb\xbf"
RULE = {"whole": "whole_numbers", "amount": "amounts", "share": "shares"}
SIX_MODULES = (further, lineage, private_detail, relations, sandbox, selection)
FILE_MODULES = {"pathlib", "os", "io", "shutil", "tempfile", "glob", "mmap"}
FILE_CALLS = {
    "open",
    "read_bytes",
    "read_text",
    "write_bytes",
    "write_text",
    "is_file",
    "is_dir",
    "exists",
    "iterdir",
    "glob",
    "rglob",
    "stat",
    "listdir",
    "scandir",
    "walk",
}
DIGITS = "0123456789"
Tables = dict[str, object]
World = tuple[Mapping[str, object], DeclaredFormat]


def _names(columns: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    return tuple(name for name, _kind in columns)


def _entry(
    role: str, columns: tuple[tuple[str, str], ...] | None = None
) -> dict[str, object]:
    chosen = COLUMNS[role] if columns is None else columns
    return {
        "role": role,
        "file": FILES[role],
        "columns": [{"name": name, "kind": kind} for name, kind in chosen],
    }


def _table(role: str, *rows: tuple[str, ...]) -> bytes:
    return table_bytes(_names(COLUMNS[role]), rows or (ROWS[role],))


def _handed(*roles: str) -> dict[str, bytes]:
    return {role: _table(role) for role in roles}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _declared(tables: Mapping[str, bytes], *roles: str) -> DeclaredFormat:
    return read_declaration(declaration_bytes([_entry(role) for role in roles], tables))


def _load(
    tables: Mapping[str, object],
    declared: DeclaredFormat,
    grant: SandboxGrant | None = GRANT,
    *,
    mounts: frozenset[str] = MOUNTS,
    role: str = ROLE,
    log: list[str] | None = None,
):
    return load_further(
        tables,
        declared,
        REFERENCE,
        grant,
        needed_mounts=mounts,
        needed_role=role,
        log=log,
    )


# T1: the way in.


def test_two_handed_tables_load_and_carry_the_digest_of_their_bytes() -> None:
    tables = _handed(*REQUIRED)
    loaded = _load(tables, _declared(tables, *REQUIRED))
    assert loaded.nationality.sha256 == _sha(tables["nationality_mix"])
    assert loaded.salary.sha256 == _sha(tables["salary_spread"])
    assert loaded.nationality.rows == (
        {"act": ACTIVITY, "grp": "sentinel_alpha", "n": "4187"},
    )
    assert loaded.salary.rows[0]["pay"] == "91.25"
    assert loaded.nationality.file_name == FILES["nationality_mix"]
    assert (loaded.salary.period, loaded.salary.population) == (PERIOD, POPULATION)
    assert [report.sha256 for report in loaded.reports] == [
        _sha(tables[role]) for role in REQUIRED
    ]
    assert loaded.gender.status == "not_drawn"
    assert loaded.gender.table is None
    assert loaded.gender.chain == ()


@pytest.mark.parametrize("mark", [b"", BOM], ids=["plain", "byte_order_mark"])
def test_digest_equals_the_one_of_the_handed_bytes(mark: bytes) -> None:
    plain = _table("nationality_mix")
    tables = {**_handed(*REQUIRED), "nationality_mix": mark + plain}
    declared = _declared(tables, *REQUIRED)
    assert _outcome(tables, declared) == "loaded"
    loaded = _load(tables, declared)
    assert loaded.nationality.sha256 == _sha(mark + plain)
    assert loaded.nationality.rows == (
        {"act": ACTIVITY, "grp": "sentinel_alpha", "n": "4187"},
    )


def test_digest_of_the_decoded_text_is_not_the_digest_of_the_bytes() -> None:
    plain = _table("nationality_mix")
    tables = {**_handed(*REQUIRED), "nationality_mix": BOM + plain}
    entries = [
        {**_entry("nationality_mix"), "sha256": _sha(plain)},
        _entry("salary_spread"),
    ]
    declared = read_declaration(declaration_bytes(entries, tables))
    assert _outcome(tables, declared) == "digest"


@pytest.mark.parametrize("role", ALL)
def test_one_changed_byte_refuses_with_digest(role: str) -> None:
    tables = _handed(*ALL)
    declared = _declared(tables, *ALL)
    data = tables[role]
    changed = {**tables, role: data[:-3] + bytes([data[-3] ^ 1]) + data[-2:]}
    assert len(changed[role]) == len(data)
    assert _outcome(changed, declared) == "digest"
    assert _outcome(tables, declared) == "loaded"


def test_handed_gender_table_is_drawn_from_its_own_bytes() -> None:
    tables = _handed(*ALL)
    loaded = _load(tables, _declared(tables, *ALL))
    assert loaded.gender.status == "drawn"
    assert loaded.gender.table is not None
    assert loaded.gender.table.rows == (
        {"occ": "6", "act": ACTIVITY, "grp": "sentinel_gamma", "n": "9743"},
    )
    assert loaded.gender.table.sha256 == _sha(tables[GENDER])
    assert [chain.sha256 for chain in loaded.gender.chain] == [_sha(tables[GENDER])]
    assert len(loaded.reports) == len(ALL)


@pytest.mark.parametrize("declare", [False, True], ids=["undeclared", "declared"])
def test_gender_table_that_is_not_handed_is_not_drawn(declare: bool) -> None:
    tables = _handed(*REQUIRED)
    roles = ALL if declare else REQUIRED
    log: list[str] = []
    loaded = _load(tables, _declared(tables, *roles), log=log)
    assert loaded.gender.status == "not_drawn"
    assert loaded.gender.table is None
    assert loaded.gender.chain == ()
    assert log == ["further_load", GENDER, *REQUIRED]


def _without(role: str) -> World:
    """The required role is declared and not handed."""
    tables = _handed(*(name for name in REQUIRED if name != role))
    return tables, _declared(tables, *REQUIRED)


def _undeclared(role: str, *, hand: bool) -> World:
    """The required role has no entry; it is handed or not."""
    kept = tuple(name for name in REQUIRED if name != role)
    tables = _handed(*(REQUIRED if hand else kept))
    return tables, _declared(tables, *kept)


def _extra(role: str) -> World:
    """A role is handed and no entry declares it."""
    tables: Tables = {**_handed(*REQUIRED), role: _table(GENDER)}
    return tables, _declared(_handed(*REQUIRED), *REQUIRED)


def _gender(data: object, *, digest: str | None = None) -> World:
    """The gender table is declared and handed as `data`; the rest is sound."""
    tables: Tables = {**_handed(*REQUIRED), GENDER: data}
    entry = _entry(GENDER)
    if digest is not None:
        entry["sha256"] = digest
    entries = [*(_entry(role) for role in REQUIRED), entry]
    known = {role: data for role, data in tables.items() if isinstance(data, bytes)}
    return tables, read_declaration(declaration_bytes(entries, known))


def _gender_rows(
    header: tuple[str, ...], *rows: tuple[str, ...]
) -> Callable[[], World]:
    return lambda: _gender(table_bytes(header, rows))


def _no_declared_digest() -> World:
    """A declaration built by hand names no digest for one table."""
    tables = _handed(*REQUIRED)
    declared = _declared(tables, *REQUIRED)
    further_tables = tuple(
        dataclasses.replace(item, expected_sha256=None)
        if item.role == "nationality_mix"
        else item
        for item in declared.further
    )
    return tables, dataclasses.replace(declared, further=further_tables)


_HEADER = _names(COLUMNS[GENDER])
_ROW = ROWS[GENDER]
REFUSALS = [
    pytest.param(lambda: _without("nationality_mix"), "readable", id="nat_not_handed"),
    pytest.param(lambda: _without("salary_spread"), "readable", id="pay_not_handed"),
    pytest.param(
        lambda: _undeclared("nationality_mix", hand=False),
        "missing_further_entry",
        id="nat_not_declared",
    ),
    pytest.param(
        lambda: _undeclared("salary_spread", hand=False),
        "missing_further_entry",
        id="pay_not_declared",
    ),
    pytest.param(
        lambda: _undeclared("nationality_mix", hand=True),
        "missing_further_entry",
        id="nat_handed_not_declared",
    ),
    pytest.param(lambda: _extra(GENDER), "undeclared_table", id="gender_undeclared"),
    pytest.param(
        lambda: _extra("sentinel_role"), "undeclared_table", id="unknown_role_handed"
    ),
    pytest.param(
        lambda: _gender(b"\xffsentinel_gamma"), "readable", id="gender_not_utf8"
    ),
    pytest.param(lambda: _gender(b""), "readable", id="gender_empty"),
    pytest.param(lambda: _gender(None), "readable", id="gender_none"),
    pytest.param(
        lambda: _gender(_table(GENDER).decode(), digest=_sha(_table(GENDER))),
        "readable",
        id="gender_text_not_bytes",
    ),
    pytest.param(
        lambda: _gender(_table(GENDER), digest=NOT_HANDED_SHA256),
        "digest",
        id="gender_other_digest",
    ),
    pytest.param(
        _gender_rows((*_HEADER, "sentinel_extra"), (*_ROW, "sentinel_cell")),
        "columns_known",
        id="gender_unknown_column",
    ),
    pytest.param(
        _gender_rows((*_HEADER, "sentinel_name"), (*_ROW, "sentinel_cell")),
        "columns_known;no_identifying_column",
        id="gender_identifying_column",
    ),
    pytest.param(
        _gender_rows(_HEADER[:-1], _ROW[:-1]), "columns_present", id="gender_no_count"
    ),
    pytest.param(
        _gender_rows(_HEADER, _ROW[:-1]), "rows_complete", id="gender_short_row"
    ),
    pytest.param(
        _gender_rows(_HEADER, _ROW, _ROW), "one_row_per_cell", id="gender_repeat"
    ),
    pytest.param(
        _gender_rows(_HEADER, (*_ROW[:-1], "sentinel_count")),
        "whole_numbers",
        id="gender_count_not_whole",
    ),
    pytest.param(
        _gender_rows(_HEADER, ("67", *_ROW[1:])), "codes", id="gender_bad_code"
    ),
    pytest.param(_no_declared_digest, "digest", id="no_declared_digest"),
]


def _outcome(tables: Mapping[str, object], declared: DeclaredFormat) -> str:
    """The closed code of the refusal, or what happened in its place."""
    try:
        _load(tables, declared)
    except CalibrationError as refusal:
        assert refusal.args == (str(refusal),)
        return str(refusal)
    except Exception as fault:
        return f"fault:{type(fault).__name__}"
    return "loaded"


@pytest.mark.parametrize(("world", "code"), REFUSALS)
def test_each_refusal_of_the_way_in_has_its_closed_code(
    world: Callable[[], World], code: str
) -> None:
    tables, declared = world()
    assert _outcome(tables, declared) == code


def _file_uses(source: str) -> list[str]:
    """Each import of a file module and each call that opens, lists or tests a file."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
        else:
            modules = []
        found.update(
            f"import {name}" for name in modules if name.split(".")[0] in FILE_MODULES
        )
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in FILE_CALLS:
                found.add(f"call {name}")
    return sorted(found)


def test_the_six_modules_open_no_file_and_hash_the_handed_bytes_once() -> None:
    uses = {
        module.__name__.rsplit(".", 1)[1]: _file_uses(inspect.getsource(module))
        for module in SIX_MODULES
    }
    assert uses == {
        "further": [],
        "lineage": [],
        "private_detail": [],
        "relations": [],
        "sandbox": [],
        "selection": ["import pathlib"],
    }
    assert inspect.getsource(further).count("sha256(") == 1


def test_the_scan_sees_a_planted_file_use() -> None:
    planted = (
        "from pathlib import Path\nimport os.path\nPath('x').read_bytes()\nopen('x')\n"
    )
    assert _file_uses(planted) == [
        "call open",
        "call read_bytes",
        "import os.path",
        "import pathlib",
    ]


# T2: the grant.

WRONG_GRANTS = [
    (None, MOUNTS, ROLE),
    (SandboxGrant(MOUNTS, "other_role"), MOUNTS, ROLE),
    (SandboxGrant(frozenset({"other_mount"}), ROLE), MOUNTS, ROLE),
    (GRANT, MOUNTS, ""),
    (GRANT, frozenset(), ROLE),
]


@pytest.mark.parametrize(("grant", "mounts", "role"), WRONG_GRANTS)
def test_wrong_grant_looks_up_no_handed_entry(
    grant: SandboxGrant | None, mounts: frozenset[str], role: str
) -> None:
    tables = _handed(*ALL)
    seen: list[str] = []
    with pytest.raises(CalibrationError) as caught:
        _load(
            Recorded(tables, seen),
            _declared(tables, *ALL),
            grant,
            mounts=mounts,
            role=role,
        )
    assert str(caught.value) == "sandbox_refused"
    assert seen == []


def test_right_grant_is_seen_looking_up_the_handed_entries() -> None:
    tables = _handed(*ALL)
    seen: list[str] = []
    loaded = _load(Recorded(tables, seen), _declared(tables, *ALL))
    assert loaded.gender.status == "drawn"
    assert seen != []


# T3: the limits on digits.


def _load_cell(kind: str, value: str):
    """Load the two required tables with one cell of `kind` set to `value`."""
    tables = _handed(*REQUIRED)
    entries = [_entry(role) for role in REQUIRED]
    if kind == "whole":
        tables["nationality_mix"] = _table(
            "nationality_mix", (ACTIVITY, "sentinel_alpha", value)
        )
    elif kind == "share":
        entries[0] = _entry("nationality_mix", SHARE_NAT)
        tables["nationality_mix"] = table_bytes(
            _names(SHARE_NAT), ((ACTIVITY, "sentinel_alpha", "4187", value),)
        )
    else:
        tables["salary_spread"] = _table(
            "salary_spread", (*ROWS["salary_spread"][:-1], value)
        )
    return _load(tables, read_declaration(declaration_bytes(entries, tables)))


def _accepted(kind: str, value: str) -> bool:
    try:
        loaded = _load_cell(kind, value)
    except CalibrationError as error:
        assert str(error) == RULE[kind]
        return False
    table = loaded.salary if kind == "amount" else loaded.nationality
    assert value in table.rows[0].values()
    return True


def _run(count: int) -> str:
    """A whole number of `count` digits."""
    return "1" + "0" * (count - 1)


AT_THE_LIMIT = [
    ("whole", _run(WHOLE_NUMBER_DIGITS)),
    ("amount", _run(AMOUNT_INTEGER_DIGITS)),
    ("amount", "14." + "5" * AMOUNT_FRACTION_DIGITS),
    ("amount", _run(AMOUNT_INTEGER_DIGITS) + "." + "5" * AMOUNT_FRACTION_DIGITS),
    ("share", "0" * (AMOUNT_INTEGER_DIGITS - 1) + "1"),
    ("share", "0." + "5" * AMOUNT_FRACTION_DIGITS),
    ("share", "0"),
    ("share", "0." + "0" * AMOUNT_FRACTION_DIGITS),
    ("share", "1"),
    ("share", "1." + "0" * AMOUNT_FRACTION_DIGITS),
]
PAST_THE_LIMIT = [
    ("whole", _run(WHOLE_NUMBER_DIGITS + 1)),
    ("amount", _run(AMOUNT_INTEGER_DIGITS + 1)),
    ("amount", "14." + "5" * (AMOUNT_FRACTION_DIGITS + 1)),
    ("share", "0" * AMOUNT_INTEGER_DIGITS + "1"),
    ("share", "0." + "5" * (AMOUNT_FRACTION_DIGITS + 1)),
    ("share", "0." + "0" * (AMOUNT_FRACTION_DIGITS + 1)),
]


@pytest.mark.parametrize(("kind", "value"), AT_THE_LIMIT)
def test_number_at_the_limit_of_digits_is_accepted(kind: str, value: str) -> None:
    assert _accepted(kind, value)


@pytest.mark.parametrize(("kind", "value"), PAST_THE_LIMIT)
def test_number_one_past_the_limit_of_digits_is_refused(kind: str, value: str) -> None:
    assert not _accepted(kind, value)


def test_share_above_one_is_refused_inside_the_limits() -> None:
    assert not _accepted("share", "1." + "0" * (AMOUNT_FRACTION_DIGITS - 1) + "1")


def _digit_run(text: str, most: int) -> bool:
    return 0 < len(text) <= most and all(char in DIGITS for char in text)


def _slow(kind: str, text: str) -> bool:
    """The rule in plain steps: digits, one point at most, the limits, the range."""
    if kind == "whole":
        return _digit_run(text, WHOLE_NUMBER_DIGITS)
    whole, point, fraction = text.partition(".")
    if not _digit_run(whole, AMOUNT_INTEGER_DIGITS):
        return False
    value = Fraction(int(whole))
    if point:
        if not _digit_run(fraction, AMOUNT_FRACTION_DIGITS):
            return False
        value += Fraction(int(fraction), 10 ** len(fraction))
    if kind == "amount":
        return value > 0
    return 0 <= value <= 1


def _runs(limit: int) -> st.SearchStrategy[str]:
    """Runs of digits whose length lies below, at and one past `limit`."""
    sizes = st.sampled_from((0, 1, 2, limit - 1, limit, limit + 1))
    return st.one_of(
        sizes.map(lambda size: "0" * size),
        sizes.map(lambda size: ("0" * size)[:-1] + "1" if size else ""),
        sizes.flatmap(
            lambda size: st.text(alphabet="0159", min_size=size, max_size=size)
        ),
    )


NUMBERS = st.one_of(
    st.text(alphabet="0159.", max_size=AMOUNT_INTEGER_DIGITS + AMOUNT_FRACTION_DIGITS),
    _runs(WHOLE_NUMBER_DIGITS),
    st.builds(
        lambda whole, fraction: f"{whole}.{fraction}",
        _runs(AMOUNT_INTEGER_DIGITS),
        _runs(AMOUNT_FRACTION_DIGITS),
    ),
)


@given(kind=st.sampled_from(sorted(RULE)), text=NUMBERS)
def test_drawn_numbers_follow_the_plain_slow_rule(kind: str, text: str) -> None:
    assert _accepted(kind, text) == _slow(kind, text)


# T4: nothing prints a cell.

VALUE_CLASSES = {
    "Anchor",
    "CategoryMap",
    "CoverageGap",
    "FurtherInputs",
    "FurtherTable",
    "GenderState",
    "PayMap",
    "PrivateCheck",
    "PublicOffer",
    "SandboxGrant",
    "Selection",
    "SelectionRequest",
    "SizeRelation",
    "SourceChain",
}
SENTINEL = "sentinel-leak-token"


def _value_classes() -> list[type]:
    return [
        value
        for module in SIX_MODULES
        for value in vars(module).values()
        if isinstance(value, type)
        and dataclasses.is_dataclass(value)
        and value.__module__ == module.__name__
    ]


def _holds(text: str, word: str) -> bool:
    if len(word) == 1:
        return word in re.split(r"[^A-Za-z0-9]+", text)
    return word in text


def _texts(value: object) -> tuple[str, ...]:
    found = [str(value), repr(value), format(value)]
    if isinstance(value, BaseException):
        found.append(repr(value.args))
        for linked in (value.__cause__, value.__context__):
            if linked is not None:
                found.extend(_texts(linked))
    return tuple(found)


def _assert_hidden(value: object, words: tuple[str, ...]) -> None:
    for text in _texts(value):
        for word in words:
            assert not _holds(text, word)


def _planted(tables: Mapping[str, object], declared: DeclaredFormat) -> tuple[str, ...]:
    digests = [
        item.expected_sha256
        for item in declared.further
        if item.expected_sha256 is not None
    ]
    digests.extend(_sha(data) for data in tables.values() if isinstance(data, bytes))
    return (*CELLS, *digests, declared.sha256)


def test_the_value_classes_of_the_six_modules_are_the_listed_ones() -> None:
    assert {found.__name__ for found in _value_classes()} == VALUE_CLASSES


@pytest.mark.parametrize("cls", _value_classes(), ids=lambda cls: cls.__name__)
def test_value_class_prints_only_its_own_name(cls: type) -> None:
    names = [field.name for field in dataclasses.fields(cls)]
    planted = {name: (SENTINEL, ((SENTINEL, SENTINEL),)) for name in names}
    value = cls(**planted)
    assert str(value) == f"{cls.__name__}()"
    assert repr(value) == f"{cls.__name__}()"
    _assert_hidden(value, (SENTINEL,))
    twin = cls(**planted)
    assert value == twin
    assert hash(value) == hash(twin)
    for name in names:
        assert value != cls(**{**planted, name: "other"})


def test_loaded_and_selected_values_show_no_planted_word() -> None:
    tables = _handed(*ALL)
    declared = _declared(tables, *ALL)
    log: list[str] = []
    loaded = _load(tables, declared, log=log)

    def select(measure: str, mapping: CategoryMap | None):
        return select_calibration(
            loaded,
            (),
            SelectionRequest(POPULATION, PERIOD, measure, frozenset({"g1"})),
            mapping,
            GRANT,
            needed_mounts=MOUNTS,
            needed_role=ROLE,
            pay_map=PayMap(True, {}, frozenset({ACTIVITY})),
            log=log,
        )

    pay = select("monthly_average_wage", None)
    mix = select(
        "nationality_share",
        CategoryMap(
            {"sentinel_alpha": "g1"}, {ACTIVITY: "sentinel_target"}, PERIOD, True
        ),
    )
    assert loaded.gender.table is not None
    assert [anchor.value for anchor in pay.anchors] == [Decimal("91.25")]
    assert [anchor.value for anchor in mix.anchors] == [Decimal(4187)]
    assert [anchor.activity for anchor in mix.anchors] == ["sentinel_target"]
    shown = (
        loaded,
        loaded.nationality,
        loaded.salary,
        loaded.gender,
        loaded.gender.table,
        *loaded.gender.chain,
        *loaded.reports,
        pay,
        *pay.anchors,
        *(anchor.chain for anchor in pay.anchors),
        *pay.gaps,
        mix,
        *mix.anchors,
        *mix.gaps,
        (loaded, pay.anchors, mix.anchors),
    )
    words = _planted(tables, declared)
    for value in shown:
        _assert_hidden(value, words)
    assert log == ["further_load", *(GENDER, *REQUIRED), "select", "select"]
    for line in log:
        _assert_hidden(line, words)


def _ending(
    tables: Mapping[str, object], declared: DeclaredFormat, log: list[str]
) -> Exception | None:
    """What the load ends with: its refusal, another fault, or nothing when it loads."""
    try:
        _load(tables, declared, log=log)
    except Exception as fault:
        return fault
    return None


@pytest.mark.parametrize(("world", "code"), REFUSALS)
def test_no_refusal_or_log_line_holds_a_planted_word(
    world: Callable[[], World], code: str
) -> None:
    tables, declared = world()
    log: list[str] = []
    caught = _ending(tables, declared, log)
    assert isinstance(caught, CalibrationError)
    words = _planted(tables, declared)
    _assert_hidden(caught, words)
    assert caught.__cause__ is None
    assert caught.__context__ is None
    for line in log:
        _assert_hidden(line, words)
    assert set(log) <= {"further_load", *ALL}
    assert str(caught) == code
