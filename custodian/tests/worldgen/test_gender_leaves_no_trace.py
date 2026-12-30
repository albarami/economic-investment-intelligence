"""Decision 0037 item 3, SYN-13: no other field follows the gender of a worker.

A search for names cannot find a proxy under another name. So the same invented
world is generated three times: without a gender, with one, and with the two
codes exchanged. Whatever differs beside the one field would be a proxy of it.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from custodian.tests.worldgen import test_window_linkage as pattern
from custodian.tests.worldgen.test_employment_gender import invented_gender
from custodian.tests.worldgen.test_month_feed import GROUPS
from custodian.tests.worldgen.test_month_spells import SEED, rates, world

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.worldgen.employment.gender import (
    ABSENT_GENDER,
    PreparedGender,
    prepare_gender,
)
from eii_custodian.worldgen.employment.spells import derive_spells

JOBS = "employment.v1"
SPELLS = "employment_spell.csv"
OTHER = {"g1": "g2", "g2": "g1"}
FORMS = ("absent", "drawn", "exchanged")


def generated(folder: Path, form: str, ready: PreparedGender) -> pattern.Window:
    """One window of all three generators, linked; only the gender differs."""
    december, _bare = world(240)
    _walk, companies = pattern.invented_walk()
    gender = ABSENT_GENDER if form == "absent" else ready
    if form == "exchanged":
        gender = replace(
            ready,
            strata={
                cell: tuple((OTHER[code], weight) for code, weight in codes)
                for cell, codes in ready.strata.items()
            },
        )
    if form != "absent":
        codes = ("g1", "g2", "g2") if form == "drawn" else ("g2", "g1", "g1")
        december = replace(
            december,
            stock=tuple(
                {**row, "gender": codes[index % 3]}
                for index, row in enumerate(december.stock)
            ),
            sidecar={**december.sidecar, "gender": gender.metadata()},
        )
    walk = derive_spells(
        december,
        companies,
        rates("0.05", "0.05", "0.5"),
        GROUPS,
        seed=SEED,
        gender=gender,
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            pattern,
            "write_jobs",
            partial(
                pattern.write_jobs,
                gender_status=gender.status,
                gender_declaration=gender.declaration,
            ),
        )
        made = pattern.generate(folder, walk, companies)
    pattern.linked(made)
    return made


@pytest.fixture(scope="module")
def made(tmp_path_factory) -> dict[str, pattern.Window]:
    root = tmp_path_factory.mktemp("gender")
    ready = prepare_gender(*invented_gender(root / "mix"))
    return {form: generated(root / form, form, ready) for form in FORMS}


def spells(window: pattern.Window) -> list[dict[str, str]]:
    return pattern.table(window.bundles[JOBS] / SPELLS)


def without_gender(window: pattern.Window) -> list[dict[str, str]]:
    return [
        {name: value for name, value in row.items() if name != "gender"}
        for row in spells(window)
    ]


def files(window: pattern.Window) -> dict[str, bytes]:
    """Every file that the run left, but the table that holds the field.

    The sum of that table and the note that no gender was drawn are taken out;
    nothing else is.
    """
    kept = {}
    for path in sorted(window.root.rglob("*")):
        name = str(path.relative_to(window.root))
        if not path.is_file() or path.name == SPELLS:
            continue
        kept[name] = path.read_bytes()
        if path.parent.name not in ("feed", "scratch"):
            continue
        document = json.loads(kept[name])
        if path.name == "feed_manifest.json":
            (row,) = document["tables"]
            assert row["file"] == SPELLS
            table = (path.parent / SPELLS).read_bytes()
            assert row.pop("sha256") == hashlib.sha256(table).hexdigest()
        elif path.name == "coverage.json":
            gaps = document["known_gaps"]
            document["known_gaps"] = [gap for gap in gaps if gap != GENDER_GAP]
        kept[name] = json.dumps(document).encode()
    return kept


def test_the_three_worlds_differ_in_the_gender(made) -> None:
    absent, drawn, exchanged = (
        [row["gender"] for row in spells(made[form])] for form in FORMS
    )
    assert set(absent) == {""}
    assert set(drawn) == {"g1", "g2"}
    assert exchanged == [OTHER[code] for code in drawn]
    counts = Counter(drawn)
    assert counts["g1"] != counts["g2"]


@pytest.mark.parametrize("form", FORMS[1:])
def test_no_other_field_of_a_job_follows_the_gender(made, form: str) -> None:
    rows = without_gender(made["absent"])
    assert rows
    assert without_gender(made[form]) == rows


@pytest.mark.parametrize("form", FORMS[1:])
def test_no_byte_of_any_other_file_follows_the_gender(made, form: str) -> None:
    kept = files(made["absent"])
    assert {name.split("/")[0] for name in kept} >= {
        "register",
        "feed",
        "homes",
        "pay",
        "linked",
    }
    assert {
        "linked/linked_job_month.csv",
        "linked/linked_resident_month.csv",
        "linked/linkage_report.json",
    } <= set(kept)
    for name, body in kept.items():
        if name.endswith(".csv"):
            assert len(body.splitlines()) > 1, f"{name} has no row"
    assert files(made[form]) == kept


def test_the_gender_stands_in_no_other_header(made) -> None:
    window = made["drawn"]
    seen = 0
    for path in window.root.rglob("*.csv"):
        header = path.read_text("utf-8").splitlines()[0].split(",")
        assert ("gender" in header) is (path.name == SPELLS), path.name
        seen += 1
    assert seen > 2


def test_the_coverage_says_whether_a_gender_was_drawn(made) -> None:
    for form in FORMS:
        body = (made[form].bundles[JOBS] / "coverage.json").read_text("utf-8")
        gaps = json.loads(body)["known_gaps"]
        assert (GENDER_GAP in gaps) is (form == "absent")
