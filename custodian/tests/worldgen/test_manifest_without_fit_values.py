"""S4-T03 with decisions 0062 and 0219: the manifest holds no value of 0062.

The names are read from the record itself, so a value that is added to it later
is covered too. Two values have no dotted name; for them the words of their label
in the record stand. A bare number, or a value under other words, cannot be told
from another text: that no meaning of the record is there needs a reader.
"""

from __future__ import annotations

import re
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
HOUSING = ("pop.housing_split", "pop.housing_split_drift", "pop.municipal_total")


@cache
def names() -> tuple[str, ...]:
    return tuple(sorted(set(NAME.findall(RECORD.read_text("utf-8"))) - {FILE}))


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split())


@cache
def labels() -> tuple[str, ...]:
    """The labels of three words or more in the table of values of the record."""
    found = set()
    for row in re.findall(
        r"^\| \d+[a-c]? \| ([^|]+) \|", RECORD.read_text("utf-8"), re.MULTILINE
    ):
        for part in re.sub(r"`[^`]*`", "", row).split(","):
            words = plain(part)
            if len(words.split()) > 2 and not words.startswith("part of"):
                found.add(words)
    return tuple(sorted(found))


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
            WORDS.search(text)
            or any(name in text for name in names())
            or any(label in plain(text) for label in labels())
            for text in texts({key: row})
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


def test_the_labels_without_a_dotted_name_are_read_from_the_record() -> None:
    assert labels() == ("fit wide level for every drawn share", "x1 minimum zones")


@pytest.mark.parametrize(
    "words",
    [
        "Fit-wide level for every drawn share: 95%",
        "the fit wide level\n  for every drawn share",
        "X1 minimum zones, 54",
    ],
)
def test_a_label_of_the_record_inside_a_rule_is_seen(words: str) -> None:
    raw = loaded()
    for key in HOUSING:
        row = {**raw[key], "rule": f"{raw[key]['rule']}; {words}"}
        assert carried({**raw, key: row}) == [key]


def test_the_three_housing_entries_stand_and_no_value_of_the_record() -> None:
    raw = loaded()
    assert set(HOUSING) <= set(raw)
    assert carried(raw) == []
    check(raw=raw)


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
