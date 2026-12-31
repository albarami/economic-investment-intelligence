"""S4-T03 with decisions 0062 and 0219: the manifest holds no value of 0062.

The table of values of the record is read row by row, and each part of each label
is looked for in the manifest: a dotted name, a label of several words, a code word
in capitals, the number of a check. The words that name a method of the record are
looked for too. One part is not: the word "years" of row 8, an ordinary word, where
the record itself says that no years apply. A bare number, or a value under other
words, cannot be told from another text: that needs a reader.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_calibration_keys import check, loaded, refusal

from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest

ROOT = repository_root(Path(__file__))
RECORD = ROOT / "docs/decisions/0062-the-tolerances-of-the-calibration-fit.md"
ROSTER = ROOT / "custodian/worldgen/calibration_fit_roster.yaml"
NAME = re.compile(r"`((?:fit|scorecard)\.[A-Za-z0-9_.]+)`")
FILE = "scorecard.yaml"
WORDS = re.compile(
    r"(?<![a-z0-9])(?:fit|scorecard)\.[a-z]|0062|toleranc|estimator|ratio_definition"
    r"|tie_rule|eligibility",
    re.IGNORECASE,
)
NAMES_OF_THE_RECORD = 33
ROWS_OF_THE_RECORD = 21
# A code word of a label, or the number of a check: SPREAD, MOVEMENT_AGE, F19, X1.
CODE = re.compile(r"\b(?:[A-Z][A-Z_]{3,}|[FX]\d+)\b")
# The methods that the record settles, each by the words with which it names them.
METHODS = (
    "Rule B",
    "Rule H",
    "Rule W",
    "Rule A",
    "Bonferroni",
    "Hyndman",
    "Spearman",
    "mid-ranks",
    "type-7",
    "extra allowance",
    "leave-one-out",
    "Exact tails",
    "district medians",
)
# One entry of document 05 holds the words of a label, "movement age", in its own name.
# That name, whole and as the key of the entry, tells no value. Each word inside the
# entry is judged as in every other.
NAMED_BY_DOCUMENT_05 = frozenset({"mob.movement_age_bands"})
HOUSING = ("pop.housing_split", "pop.housing_split_drift", "pop.municipal_total")


@cache
def names() -> tuple[str, ...]:
    return tuple(sorted(set(NAME.findall(RECORD.read_text("utf-8"))) - {FILE}))


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


@dataclass(frozen=True)
class Value:
    """One row of the table of the record: how each part of its label is known."""

    row: str
    names: frozenset[str]
    labels: frozenset[str]
    codes: frozenset[str]
    ordinary: frozenset[str]


def value(row: str, label: str) -> Value:
    bare = re.sub(r"`[^`]*`", "", label)
    parts = {" ".join(part.split()) for part in bare.split(",")} - {""}
    parts = {part for part in parts if not part.startswith("part of")}
    codes = {word for part in parts for word in CODE.findall(part)}
    labels = {plain(part) for part in parts if len(plain(part).split()) > 1}
    return Value(
        row,
        frozenset(NAME.findall(label)),
        frozenset(labels),
        frozenset(codes),
        frozenset(p for p in parts if plain(p) not in labels and not CODE.search(p)),
    )


@cache
def values() -> tuple[Value, ...]:
    """Every row of the table of values of the record."""
    rows = re.findall(
        r"^\| (\d+[a-c]?) \| ([^|]+) \|", RECORD.read_text("utf-8"), re.MULTILINE
    )
    return tuple(value(row, label) for row, label in rows)


def told(text: str) -> bool:
    """Whether a text tells a value of the record, by any of its marks."""
    flat = f" {plain(text)} "
    return bool(
        WORDS.search(text)
        or any(name in text for name in names())
        or any(f" {plain(word)} " in flat for word in METHODS)
        or any(f" {label} " in flat for row in values() for label in row.labels)
        or set(re.findall(r"[A-Za-z0-9_]+", text))
        & {c for v in values() for c in v.codes}
    )


def texts(value: object):
    if isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from texts(item)
    else:
        yield str(value)


def carried(raw: dict) -> list[str]:
    """The entries that carry a name or a word of the record, in any place."""
    return sorted(
        key
        for key, row in raw.items()
        if any(
            told(text)
            for text in texts(row if key in NAMED_BY_DOCUMENT_05 else {key: row})
        )
    )


def test_the_names_are_those_of_the_record_and_of_the_roster() -> None:
    rows = yaml.safe_load(ROSTER.read_bytes())

    def references(value: object):
        if isinstance(value, dict):
            method = str(value.get("method", ""))
            if method.startswith("decision0062.value") and value.get("tolerance_ref"):
                yield value["tolerance_ref"]
            for item in value.values():
                yield from references(item)
        elif isinstance(value, list):
            for item in value:
                yield from references(item)

    used = set(references(rows))
    assert len(names()) == NAMES_OF_THE_RECORD
    assert len(used) >= 10
    assert used <= set(names())


def test_the_three_housing_entries_stand_and_no_value_of_the_record() -> None:
    raw = loaded()
    assert set(HOUSING) <= set(raw)
    assert carried(raw) == []
    check(raw=raw)


def test_every_row_of_the_record_is_known_by_a_mark() -> None:
    rows = values()
    assert len(rows) == ROWS_OF_THE_RECORD
    headings = re.findall(
        r"^### (\d+)\. [A-Z]", RECORD.read_text("utf-8"), re.MULTILINE
    )
    assert {re.sub(r"\D", "", row.row) for row in rows} == {"0", *headings}
    assert [row.row for row in rows if not row.names | row.labels | row.codes] == []
    assert {name for row in rows for name in row.names} <= set(names())
    assert {(row.row, word) for row in rows for word in row.ordinary} == {
        ("8", "years")
    }
    without = {row.row: row.labels | row.codes for row in rows if not row.names}
    assert without == {
        "0": {"fit wide level for every drawn share"},
        "6": {"f15 estimator", "tie rule", "district rule", "F15"},
        "16b": {"x1 minimum zones", "X1"},
    }


def test_the_methods_are_named_in_the_record_with_these_words() -> None:
    text = f" {plain(RECORD.read_text('utf-8'))} "
    assert [word for word in METHODS if f" {plain(word)} " not in text] == []


@pytest.mark.parametrize("row", values(), ids=lambda row: row.row)
def test_each_part_of_each_label_is_seen_in_each_housing_entry(row: Value) -> None:
    raw = loaded()
    for mark in sorted(row.names | row.labels | row.codes):
        for key in HOUSING:
            more = {**raw[key], "rule": f"{raw[key]['rule']}; {mark}: 0.10"}
            assert carried({**raw, key: more}) == [key], (key, mark)


def test_only_the_whole_name_of_document_05_is_let_through() -> None:
    table = (ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md").read_text("utf-8")
    raw = loaded()
    for name in NAMED_BY_DOCUMENT_05:
        assert table.count(f"\n| `{name}` |") == 1
        assert told(name)
        assert name in raw
        for near in (name[:-1], f"{name}.x", name.upper(), "mob.movement_age"):
            assert carried({near: raw[name]}) == [near]
        assert carried({"pop.housing_split": {**raw[name], "rule": name}})


@pytest.mark.parametrize("row", values(), ids=lambda row: row.row)
def test_each_part_of_each_label_is_seen_inside_the_named_entry(row: Value) -> None:
    raw = loaded()
    for mark in sorted(row.names | row.labels | row.codes):
        for name in NAMED_BY_DOCUMENT_05:
            more = {**raw[name], "rule": f"{raw[name]['rule']}; {mark}: 0.10"}
            assert carried({**raw, name: more}) == [name], (name, mark)


@pytest.mark.parametrize("word", METHODS)
def test_the_words_of_a_method_are_seen(word: str) -> None:
    row = loaded()["pop.housing_split"]
    assert carried({"pop.housing_split": {**row, "rule": f"see {word}, 0.10"}})


@pytest.mark.parametrize("words", ["MINIMUM VENUES, 54", "the minimum\n  venues, 54"])
def test_a_label_is_seen_in_capitals_and_over_a_line_break(words: str) -> None:
    """No other mark tells this label, so it is the label itself that is seen."""
    assert "minimum venues" in {label for row in values() for label in row.labels}
    row = loaded()["pop.housing_split"]
    assert carried({"pop.housing_split": {**row, "rule": f"see {words}"}})
    other = words.casefold().replace("venues", "places")
    assert not carried({"pop.housing_split": {**row, "rule": f"see {other}"}})


@pytest.mark.parametrize("name", names())
def test_an_entry_under_a_name_of_the_record_is_seen_and_refused(name: str) -> None:
    raw = loaded()
    more = {**raw, name: raw["pop.housing_split_drift"]}
    assert carried(more) == [name]
    with refusal(f"entry without a row: ['{name}']"):
        check(raw=more)


@pytest.mark.parametrize("name", names())
def test_a_name_of_the_record_inside_a_housing_entry_is_seen(name: str) -> None:
    raw = loaded()
    for key in HOUSING:
        row = {**raw[key], "rule": f"{raw[key]['rule']}; see {name}"}
        assert carried({**raw, key: row}) == [key]


@pytest.mark.parametrize("key", HOUSING)
@pytest.mark.parametrize("field", ["tolerance", "estimator", "tie_rule"])
def test_a_field_for_a_value_of_the_record_is_refused(key: str, field: str) -> None:
    row = {**loaded()[key], field: "0.10"}
    assert carried({key: row}) == [key]
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(yaml.safe_dump({key: row}).encode(), ())


def test_a_value_under_a_new_name_is_refused_by_the_closed_list() -> None:
    raw = loaded()
    more = {**raw, "pop.allowed_gap": raw["pop.housing_split_drift"]}
    assert carried(more) == []
    with refusal("entry without a row: ['pop.allowed_gap']"):
        check(raw=more)
