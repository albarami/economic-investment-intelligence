"""Decision 0037 item 3, SYN-13: no other field follows the gender of a worker.

A search for names cannot find a proxy under another name. So the same invented
world is generated three times: without a gender, with one, and with the two
codes exchanged. Whatever differs beside the one field would be a proxy of it.

The December jobs and homes, the pay references of December and the register are
handed in by the fixtures: their own generators stand outside this proof. So does
the movement feed. Released statistics with a gender do not exist yet; where the
field may stand at all is held by `test_gender_allowed_places.py`.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest
from custodian.tests.test_dat141_schema_scan import _denied_category
from custodian.tests.worldgen import test_window_linkage as pattern
from custodian.tests.worldgen.test_employment_gender import invented_gender
from custodian.tests.worldgen.test_month_feed import GROUPS
from custodian.tests.worldgen.test_month_spells import SEED, rates, world

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.linkage.bundles import _header
from eii_custodian.worldgen.employment.gender import (
    ABSENT_GENDER,
    PreparedGender,
    prepare_gender,
)
from eii_custodian.worldgen.employment.spells import derive_spells

JOBS = "employment.v1"
SPELLS = "employment_spell.csv"
JOB_TABLES = {f"feed/{SPELLS}", f"scratch/{SPELLS}"}
JOB_DOCUMENTS = {
    f"{folder}/{name}"
    for folder in ("feed", "scratch")
    for name in ("feed_manifest.json", "coverage.json")
}
# The register fixture brings an empty table of jobs of its own. It is compared
# byte for byte like every other file.
FIXTURE = {"register/employment/employment_spell.parquet"}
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


def without_gender(path: Path) -> bytes:
    """The table of jobs without its one field, every other field as it stands."""
    rows = pattern.table(path)
    kept = [{k: v for k, v in row.items() if k != "gender"} for row in rows]
    return json.dumps(kept).encode()


def content(root: Path, name: str) -> bytes:
    """A file as it stands, but for the two exceptions of the run of jobs.

    Its table is read without the gender. In its two documents the sum of that
    table and the note that no gender was drawn are taken out, and these two are
    compared by what they say; every other file is compared byte for byte.
    """
    path = root / name
    if name in JOB_TABLES:
        return without_gender(path)
    if name not in JOB_DOCUMENTS:
        return path.read_bytes()
    document = json.loads(path.read_bytes())
    if path.name == "feed_manifest.json":
        (row,) = document["tables"]
        assert row["file"] == path.with_name(row["file"]).name == SPELLS
        table = path.with_name(SPELLS).read_bytes()
        assert row.pop("sha256") == hashlib.sha256(table).hexdigest()
    else:
        gaps = document["known_gaps"]
        document["known_gaps"] = [gap for gap in gaps if gap != GENDER_GAP]
    return json.dumps(document).encode()


def files(root: Path) -> dict[str, bytes]:
    """Every file that the run left, by its whole path below the run."""
    names = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    return {name: content(root, name) for name in sorted(names)}


def headings(root: Path) -> set[str]:
    """Every table, by its whole path, that has a column with a sex or a gender."""
    return {
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.suffix in (".csv", ".parquet")
        and any(_denied_category(column) == "sex" for column in _header(path))
    }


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
def test_nothing_but_the_field_follows_the_gender(made, form: str) -> None:
    kept = files(made["absent"].root)
    assert set(kept) >= JOB_TABLES | JOB_DOCUMENTS | {
        "homes/residence.csv",
        "pay/salary_record.csv",
        "linked/linked_job_month.csv",
        "linked/linked_resident_month.csv",
        "linked/linkage_report.json",
    }
    for name, body in kept.items():
        if name.endswith(".csv") and name not in JOB_TABLES:
            assert len(body.splitlines()) > 1, f"{name} has no row"
        elif name in JOB_TABLES:
            assert len(json.loads(body)) > 1, f"{name} has no row"
    found = files(made[form].root)
    assert set(found) == set(kept)
    assert [name for name in kept if found[name] != kept[name]] == []


def test_the_gender_stands_in_no_other_table(made) -> None:
    for form in FORMS:
        assert headings(made[form].root) == JOB_TABLES | FIXTURE


def test_a_table_of_the_same_name_in_another_place_is_seen(tmp_path: Path) -> None:
    """The exception goes by the whole path: a second table of jobs is no place."""
    text = "person_id,gender,occupation_text\nSYN-P-1,{0},title {0}\n"
    seen = []
    for code in ("g1", "g2"):
        root = tmp_path / code
        (root / "homes").mkdir(parents=True)
        (root / "homes" / SPELLS).write_text(text.format(code), encoding="utf-8")
        assert headings(root) == {f"homes/{SPELLS}"}
        seen.append(files(root))
    assert seen[0] != seen[1]


def test_the_coverage_says_whether_a_gender_was_drawn(made) -> None:
    for form in FORMS:
        body = (made[form].bundles[JOBS] / "coverage.json").read_text("utf-8")
        gaps = json.loads(body)["known_gaps"]
        assert (GENDER_GAP in gaps) is (form == "absent")
