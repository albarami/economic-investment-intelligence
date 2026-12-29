"""The faults of an administrative feed, planted in the invented feeds and counted.

Document 05 section 11 and SYN-46. One table at a time and row by row: the rows
come in their order and leave in it, and the size of the table is handed in.
A row holds one fault at most. The tables of the register hold real companies
and are refused. No refusal, count or printed form holds a value of a row.
"""

import hashlib
from collections.abc import Generator, Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from eii_custodian.conformance.constants import (
    CONTRACT_TABLES,
    PLACEHOLDERS,
    QUARANTINE_LIMIT,
)
from eii_custodian.conformance.identifiers import ARABIC_INDIC, normalise, placeholder
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.worldgen.employment.constants import (
    EXTENDED_ARABIC_INDIC_FIRST,
    HALVING_DIVISOR,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal

Row = dict[str, str]

KINDS = ("noise", "placeholder", "free_title", "duplicate")
# The manifest entry that holds the rate of each kind (document 05 section 3.1).
RATE_KEYS = {
    "noise": "feed.identifier_noise_rate",
    "placeholder": "feed.placeholder_rate",
    "free_title": "feed.unmapped_occupation_rate",
    "duplicate": "feed.duplicate_person_rate",
}
NOISE_FORMS = ("space", "no_break_space", "lower_case", "arabic_indic_digits")
FREE_TITLE = "invented free title held by no reviewed map row"
REFUSALS = frozenset(
    {
        "DEFECT_REFUSED",
        "DEFECT_REGISTER_TABLE",
        "DEFECT_TABLE_UNKNOWN",
        "DEFECT_ROW_COUNT",
        "DEFECT_SEED",
        "DEFECT_RATE_KEYS",
        "DEFECT_RATE_INVALID",
        "DEFECTS_TOO_MANY",
        "DEFECTS_EXCEED_ROWS",
        "DEFECT_ROWS_MISMATCH",
        "DEFECT_FIELD_UNFIT",
    }
)


class FeedDefectRefusal(WorldRefusal):
    """A closed word and nothing else; any other text becomes DEFECT_REFUSED."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "DEFECT_REFUSED"
        )


@dataclass(frozen=True)
class DefectCounts:
    """How many faults of each kind: identifier fields for the first two, rows for the others."""

    noise: int
    placeholder: int
    free_title: int
    duplicate: int


@dataclass(frozen=True)
class _Table:
    """Where the faults of one table go."""

    noise: tuple[str, ...]
    placeholder: tuple[str, ...]
    titled: bool
    doubled: bool


_PERSON = ("person_id",)
_TABLES = {
    "employment_spell": _Table(
        ("person_id", "establishment_id"), ("person_id", "establishment_id"), True, True
    ),
    # A placeholder here would lose every record of the file: noise alone.
    "salary_file": _Table(("employer_establishment_id",), (), False, False),
    "salary_record": _Table(_PERSON, _PERSON, False, True),
    "residence": _Table(_PERSON, _PERSON, False, True),
}
_REGISTER_TABLES = frozenset(CONTRACT_TABLES["business_register.v1"])
# Never the empty text: the feed check counts an empty identifier as no placeholder.
_PLACEHOLDER_TEXTS = tuple(sorted(PLACEHOLDERS - {""}))
# The check's own digit table, turned round, for the first of its two digit runs.
_TO_ARABIC_INDIC = {
    plain: digit
    for digit, plain in ARABIC_INDIC.items()
    if digit < EXTENDED_ARABIC_INDIC_FIRST
}


def _table(table: str) -> _Table:
    if type(table) is not str or table not in _TABLES:
        raise FeedDefectRefusal(
            "DEFECT_REGISTER_TABLE"
            if type(table) is str and table in _REGISTER_TABLES
            else "DEFECT_TABLE_UNKNOWN"
        )
    return _TABLES[table]


def _rates(rates: Mapping[str, Fraction]) -> dict[str, Fraction]:
    if not isinstance(rates, Mapping) or set(rates) != set(RATE_KEYS.values()):
        raise FeedDefectRefusal("DEFECT_RATE_KEYS")
    for rate in rates.values():
        if type(rate) is not Fraction or not 0 <= rate <= 1:
            raise FeedDefectRefusal("DEFECT_RATE_INVALID")
    return {kind: rates[key] for kind, key in RATE_KEYS.items()}


def _whole(rate: Fraction, units: int) -> int:
    """The exact rate times the units, half up; at least one when neither is nought."""
    exact = rate * units
    twice = HALVING_DIVISOR * exact.denominator
    whole = (HALVING_DIVISOR * exact.numerator + exact.denominator) // twice
    return max(whole, 1) if exact > 0 else 0


def planned_counts(
    table: str, row_count: int, rates: Mapping[str, Fraction]
) -> DefectCounts:
    """How many faults of each kind a table of this size takes at these rates."""
    spec = _table(table)
    if type(row_count) is not int or row_count < 0:
        raise FeedDefectRefusal("DEFECT_ROW_COUNT")
    held = _rates(rates)
    return DefectCounts(
        noise=_whole(held["noise"], row_count * len(spec.noise)),
        placeholder=_whole(held["placeholder"], row_count * len(spec.placeholder)),
        free_title=_whole(held["free_title"], row_count if spec.titled else 0),
        duplicate=_whole(held["duplicate"], row_count if spec.doubled else 0),
    )


def _draw(seed: str, table: str, purpose: str, index: int) -> int:
    """A whole number fixed by the seed, the table, the purpose and the index."""
    text = "\x1f".join((seed, table, purpose, str(index)))
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest(), "big")


def _plan(
    table: str, row_count: int, counts: DefectCounts, seed: str
) -> dict[int, tuple[str, int]]:
    """The row of each fault: one in each equal stretch of the table, kinds mixed."""
    faults = [
        (kind, ordinal) for kind in KINDS for ordinal in range(getattr(counts, kind))
    ]
    stretches = sorted(
        range(len(faults)), key=lambda stretch: _draw(seed, table, "kind", stretch)
    )
    plan: dict[int, tuple[str, int]] = {}
    for stretch, fault in zip(stretches, faults, strict=True):
        low = stretch * row_count // len(faults)
        high = (stretch + 1) * row_count // len(faults)
        plan[low + _draw(seed, table, "row", stretch) % (high - low)] = fault
    return plan


def noisy(text: str, form: str, pick: int) -> str:
    """One identifier in a noisy form that `normalise` turns back into the text.

    A form that leaves this text as it is gives way to the ordinary space.
    """
    place = pick % (len(text) + 1)
    spaced = text[:place] + " " + text[place:]
    made = {
        "space": spaced,
        "no_break_space": text[:place] + "\u00a0" + text[place:],
        "lower_case": text.lower(),
        "arabic_indic_digits": text.translate(_TO_ARABIC_INDIC),
    }[form]
    return made if made != text and normalise(made) == text else spaced


def _faulted(
    spec: _Table, row: Row, fault: tuple[str, int], pick: int
) -> tuple[Row, ...]:
    """The row with its one fault, as the rows to hand on; the row itself is not changed."""
    kind, ordinal = fault
    if kind == "duplicate":
        return row, dict(row)
    if kind == "free_title":
        if (
            not {"occupation_text", "occupation_code"} <= row.keys()
            or row["occupation_text"] == FREE_TITLE
        ):
            raise FeedDefectRefusal("DEFECT_FIELD_UNFIT")
        return ({**row, "occupation_text": FREE_TITLE, "occupation_code": ""},)
    fields = spec.noise if kind == "noise" else spec.placeholder
    name = fields[pick % len(fields)]
    first = row.get(name)
    if not first or normalise(first) != first or placeholder(first):
        raise FeedDefectRefusal("DEFECT_FIELD_UNFIT")
    pick //= len(fields)
    if kind == "noise":
        form = NOISE_FORMS[ordinal % len(NOISE_FORMS)]
        return ({**row, name: noisy(first, form, pick)},)
    return ({**row, name: _PLACEHOLDER_TEXTS[pick % len(_PLACEHOLDER_TEXTS)]},)


def _stream(
    table: str,
    rows: Iterable[Row],
    row_count: int,
    plan: Mapping[int, tuple[str, int]],
    seed: str,
) -> Generator[Row, None, DefectCounts]:
    planted = dict.fromkeys(KINDS, 0)
    position = 0
    for row in rows:
        if position == row_count:
            raise FeedDefectRefusal("DEFECT_ROWS_MISMATCH")
        fault = plan.get(position)
        if fault is None:
            yield row
        else:
            pick = _draw(seed, table, "fault", position)
            yield from _faulted(_TABLES[table], row, fault, pick)
            planted[fault[0]] += 1
        position += 1
    if position != row_count:
        raise FeedDefectRefusal("DEFECT_ROWS_MISMATCH")
    return DefectCounts(**planted)


def plant_defects(
    table: str,
    rows: Iterable[Row],
    row_count: int,
    rates: Mapping[str, Fraction],
    seed: str,
) -> Generator[Row, None, DefectCounts]:
    """Yield the rows of one table with its faults; return the number planted of each kind.

    Every refusal of the table, the size, the rates or the seed is raised here,
    before a row is asked for. Placeholders and doubled rows together stay within
    the share of marked rows that the feed check allows, counted as it counts.
    A row that cannot carry its fault, and another number of rows than handed in,
    are refused where they are met. The number returned is counted row by row.
    """
    counts = planned_counts(table, row_count, rates)
    if type(seed) is not str or not seed:
        raise FeedDefectRefusal("DEFECT_SEED")
    marked = counts.placeholder + counts.duplicate
    if share_exceeds(marked, row_count + counts.duplicate, QUARANTINE_LIMIT):
        raise FeedDefectRefusal("DEFECTS_TOO_MANY")
    if counts.noise + marked + counts.free_title > row_count:
        raise FeedDefectRefusal("DEFECTS_EXCEED_ROWS")
    return _stream(table, rows, row_count, _plan(table, row_count, counts, seed), seed)
