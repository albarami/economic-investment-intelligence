"""An excluded job is a place in the pay calibration and nothing outside it.

Proposed decision 0341, on invented inputs alone. The world run does not use it.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration_fit import pay_evidence
from custodian.tests.test_wages_fit_judgement import FITTING, SOURCE
from custodian.tests.test_worldgen_wages_guards import (
    build,
    fixture,
    rewrite_csv,
    snapshot,
)
from custodian.tests.worldgen import test_fit_attached_records as attached
from custodian.tests.worldgen.test_invented_run import inputs_of

from eii_custodian.worldgen import invented_run, run_steps
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import SealedWorldError
from eii_custodian.worldgen.wages import (
    coverage,
    levels,
    month_producer,
    pay_declaration,
    reference,
    reference_places,
    spell_levels,
)
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, classify_coverage
from eii_custodian.worldgen.wages.levels import MeanAdmission
from eii_custodian.worldgen.wages.reference import PayResult
from eii_custodian.worldgen.wages.reference_places import (
    build_covered_reference,
    read_covered_reference,
)

REFERENCE = "december_pay_reference.csv"
COVERAGE = "december_coverage.csv"
MIXED = (1, 2, 3)
ALL = 4
Inputs = dict[str, Any]


def people(inputs: Inputs) -> list[str]:
    return sorted(inputs["policy"].job_excluded)


def leaving_out(inputs: Inputs, persons: Sequence[str], name: str) -> Inputs:
    flags = {p: p in persons for p in inputs["policy"].job_excluded}
    return {
        **inputs,
        "policy": replace(inputs["policy"], job_excluded=flags),
        "destination": inputs["destination"].with_name(name),
    }


def reading(inputs: Inputs) -> Inputs:
    return {k: v for k, v in inputs.items() if k != "destination"}


def without_policy_hash(result: PayResult) -> Mapping[str, Any]:
    hashes = {**result.metadata["input_hashes"], "policy": ""}
    return {**result.metadata, "input_hashes": hashes, "output_hashes": {}}


def test_without_an_excluded_job_every_byte_is_the_same(tmp_path: Path) -> None:
    inputs = fixture(tmp_path)
    before = build(inputs)
    after = build_covered_reference(**{**inputs, "destination": tmp_path / "ruled"})
    assert after == before
    assert snapshot(tmp_path / "ruled") == snapshot(inputs["destination"])


@pytest.mark.parametrize("left_out", MIXED)
def test_the_covered_jobs_keep_their_amounts_and_the_others_have_none(
    tmp_path: Path, left_out: int
) -> None:
    """Nothing of an excluded job moves to a covered one: each row stays as it was."""
    inputs = fixture(tmp_path)
    whole = build(inputs)
    everyone = people(inputs)
    for start in range(len(everyone)):
        persons = [everyone[(start + i) % len(everyone)] for i in range(left_out)]
        ruled = leaving_out(inputs, persons, f"ruled-{start}")
        before = snapshot(inputs["stock_folder"])
        found = build_covered_reference(**ruled)
        assert snapshot(inputs["stock_folder"]) == before
        assert found.reference == tuple(
            row for row in whole.reference if row["person_id"] not in persons
        )
        assert {
            row["person_id"]
            for row in found.coverage
            if row["coverage_class"] == "not_measured"
        } == set(persons)
        assert len(found.coverage) == len(everyone)
        assert without_policy_hash(found) == without_policy_hash(whole)
        # The record names the reviewed answers and not the open ones of the drawing.
        named = found.metadata["input_hashes"]["policy"]
        assert named == reference._digest(ruled["policy"])
        assert read_covered_reference(ruled["destination"], **reading(ruled)) == found


def test_a_cell_that_is_left_out_whole_gives_no_row(tmp_path: Path) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs), "ruled")
    found = build_covered_reference(**ruled)
    assert found.reference == ()
    assert {row["coverage_class"] for row in found.coverage} == {"not_measured"}
    body = (ruled["destination"] / REFERENCE).read_text(encoding="utf-8")
    assert body == ",".join(reference.REFERENCE) + "\n"
    assert read_covered_reference(ruled["destination"], **reading(ruled)) == found


def test_the_same_seed_gives_the_same_bytes_in_any_order(tmp_path: Path) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:2], "ruled")
    build_covered_reference(**ruled)
    flags = ruled["policy"].job_excluded
    again = {
        **ruled,
        "destination": tmp_path / "again",
        "employers": tuple(reversed(ruled["employers"])),
        "policy": replace(
            ruled["policy"], job_excluded=dict(reversed(list(flags.items())))
        ),
    }
    build_covered_reference(**again)
    assert snapshot(tmp_path / "again") == snapshot(ruled["destination"])


def test_the_way_of_the_world_run_still_refuses(tmp_path: Path) -> None:
    """Until the record is accepted nothing in the code calls the new module."""
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        build(ruled)
    assert not ruled["destination"].exists()
    source = repository_root(Path(__file__)) / "custodian/src"
    named = {
        path.name
        for path in source.rglob("*.py")
        if re.search("reference_places|covered_reference", path.read_text("utf-8"))
    }
    assert named == {"reference_places.py"}


@pytest.mark.parametrize(
    ("flags", "word"),
    [
        ({}, "COVERAGE_JOB_UNRESOLVED"),
        ({"one": None}, "COVERAGE_JOB_UNRESOLVED"),
        (None, "COVERAGE_POLICY_MISSING"),
    ],
)
def test_an_open_answer_on_one_job_refuses(
    tmp_path: Path, flags: dict[str, None] | None, word: str
) -> None:
    """Opening the calibration to all jobs never answers for a job by itself."""
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    policy = ruled["policy"]
    if flags is None:
        ruled["policy"] = replace(policy, reviewed=False)
    else:
        jobs = dict(policy.job_excluded)
        del jobs[people(inputs)[1]]
        jobs.update(dict.fromkeys(people(inputs)[1:2], None) if flags else {})
        ruled["policy"] = replace(policy, job_excluded=jobs)
    with pytest.raises(WorldRefusal, match=f"^{word}$"):
        build_covered_reference(**ruled)
    assert not ruled["destination"].exists()


def test_a_calibration_over_other_jobs_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    real = reference._prepare

    def fewer(**given: Any) -> Any:
        context = real(**given)
        return replace(context, coverage=context.coverage[1:])

    monkeypatch.setattr(reference, "_prepare", fewer)
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        build_covered_reference(**ruled)


def test_an_excluded_row_that_slips_through_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    monkeypatch.setattr(reference_places, "_paid", lambda rows, _coverage: rows)
    with pytest.raises(WorldRefusal, match=r"^PAY_KEYS$") as caught:
        build_covered_reference(**ruled)
    assert people(inputs)[0] not in repr(caught.value)
    assert not ruled["destination"].exists()


@pytest.mark.parametrize("place", ["stock", "inside", "above", "taken", "link"])
def test_the_destination_stands_apart_and_is_new(tmp_path: Path, place: str) -> None:
    inputs = fixture(tmp_path)
    stock = inputs["stock_folder"]
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    before = snapshot(stock)
    target = {
        "stock": stock,
        "inside": stock / "pay",
        "above": stock.parent,
        "taken": tmp_path / "taken",
        "link": tmp_path / "link",
    }[place]
    if place == "taken":
        target.mkdir()
    if place == "link":
        target.symlink_to(tmp_path / "nowhere")
    with pytest.raises(WorldRefusal, match=r"^PAY_DESTINATION$"):
        build_covered_reference(**{**ruled, "destination": target})
    assert snapshot(stock) == before


def test_no_trace_of_an_excluded_job_leaves(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    """Its name stands in the coverage file alone, and no file has a place for more."""
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")
    with caplog.at_level(logging.DEBUG):
        found = build_covered_reference(**ruled)
    files = snapshot(ruled["destination"])
    assert set(files) == {COVERAGE, REFERENCE, "pay_reference.json"}
    assert [name for name, body in files.items() if person.encode() in body] == [
        COVERAGE
    ]
    for row in csv.DictReader(files[COVERAGE].decode().splitlines()):
        assert set(row) == set(reference.COVERAGE)
    assert caplog.records == []
    assert capfd.readouterr() == ("", "")
    assert person not in repr(found)
    assert not list(tmp_path.glob("pay-stage-*"))


@pytest.mark.parametrize(
    "plant", ["reference", "coverage", "amount", "count", "statement", "file", "gone"]
)
def test_a_plant_in_the_files_is_refused(tmp_path: Path, plant: str) -> None:
    """An excluded job as a row, a covered one, a count or a statement; an amount."""
    inputs = fixture(tmp_path)
    whole = {row["person_id"]: row for row in build(inputs).reference}
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")
    build_covered_reference(**ruled)
    folder = ruled["destination"]

    def more(rows: list[Any], _headers: object) -> None:
        rows.append(whole[person])
        rows.sort(key=lambda row: row["person_id"])

    def covered(rows: list[Any], _headers: object) -> None:
        for row in rows:
            row["coverage_class"] = "covered_private"

    def amount(rows: list[Any], _headers: object) -> None:
        rows[0]["reference_net_qar"] = "2999.99"

    if plant == "reference":
        rewrite_csv(folder, REFERENCE, more)
    elif plant == "coverage":
        rewrite_csv(folder, COVERAGE, covered)
    elif plant == "amount":
        rewrite_csv(folder, REFERENCE, amount)
    elif plant == "file":
        (folder / "excluded.csv").write_text("1\n", encoding="utf-8")
    elif plant == "gone":
        (folder / COVERAGE).unlink()
    else:
        path = folder / "pay_reference.json"
        metadata = json.loads(path.read_bytes())
        if plant == "count":
            metadata["excluded_jobs"] = 1
        else:
            metadata["checks"].append(
                {"check_id": "PAY_EXCLUDED", "tolerance_ref": "exact", "passed": True}
            )
        path.write_bytes(reference._canonical(metadata))
    word = "PAY_MEMBERS" if plant in {"file", "gone"} else "PAY_OUTPUT_HASH"
    with pytest.raises(WorldRefusal, match=f"^{word}$") as caught:
        read_covered_reference(folder, **reading(ruled))
    assert person not in repr(caught.value)
    assert caught.value.__cause__ is None


def test_another_seed_does_not_read_the_files(tmp_path: Path) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    build_covered_reference(**ruled)
    with pytest.raises(WorldRefusal, match=r"^PAY_OUTPUT_HASH$"):
        read_covered_reference(
            ruled["destination"], **{**reading(ruled), "seed": "SYN-b"}
        )


def test_a_target_that_is_missed_over_all_jobs_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The level is proved with the excluded job in it, not over those who stay."""
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    real = reference._candidate

    def moved(context: Any, seed: str) -> tuple[dict[str, str], ...]:
        return tuple(
            {**row, "reference_net_qar": amount} if row["person_id"] == person else row
            for row in real(context, seed)
        )

    amount = "1.00"
    monkeypatch.setattr(reference, "_candidate", moved)
    ruled = leaving_out(inputs, [person], "ruled")
    with pytest.raises(WorldRefusal, match=r"^PAY_MEDIAN$"):
        build_covered_reference(**ruled)
    assert not ruled["destination"].exists()


@pytest.mark.parametrize(
    ("dimension", "member"), [("activity", "A"), ("occupation", "1")]
)
def test_a_published_mean_never_takes_in_an_excluded_job(
    tmp_path: Path, dimension: str, member: str
) -> None:
    inputs = fixture(tmp_path)
    admission = MeanAdmission(
        source_id="invented",
        category="invented",
        dimension=dimension,
        members=(member,),
        basis="net",
        population="covered_private",
        period="2025-12",
        confirmed=True,
    )
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        build_covered_reference(**{**ruled, "mean_admissions": (admission,)})
    other = replace(admission, members=("another",))
    with pytest.raises(WorldRefusal, match=r"^PAY_MEAN_PRIORITY$"):
        build_covered_reference(**{**ruled, "mean_admissions": (other,)})


class SecondTime(dict[str, bool]):
    """Gives its answers once. Asked again it raises, with the name of a person."""

    def __init__(self, flags: Mapping[str, bool], told: str) -> None:
        super().__init__(flags)
        self.told, self.asked = told, 0

    def items(self) -> Any:
        self.asked += 1
        if self.asked > 1:
            raise RuntimeError(self.told)
        return super().items()


class Turning(tuple[Any, ...]):
    """A sequence that is another one from its second reading on."""

    later: tuple[Any, ...]
    asked: int

    def __new__(cls, first: Sequence[Any], later: Sequence[Any]) -> Turning:
        made = super().__new__(cls, first)
        made.later, made.asked = tuple(later), 0
        return made

    def __iter__(self) -> Any:
        self.asked += 1
        return super().__iter__() if self.asked == 1 else iter(self.later)


def chain(error: BaseException) -> list[BaseException]:
    found: list[BaseException] = []
    while error is not None and error not in found:
        found.append(error)
        error = error.__cause__ or error.__context__  # type: ignore[assignment]
    return found


@pytest.mark.parametrize(
    ("field", "word"),
    [
        ("job_excluded", "COVERAGE_JOB_UNRESOLVED"),
        ("activity_excluded", "COVERAGE_POLICY_MISSING"),
        ("employer_excluded", "COVERAGE_EMPLOYER_UNRESOLVED"),
    ],
)
def test_the_answers_are_read_once_and_a_failed_reading_tells_no_name(
    tmp_path: Path, field: str, word: str
) -> None:
    """Judged and hashed is the same reading, and its error never leaves."""
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")
    companies = {e.establishment_id: False for e in inputs["employers"]}
    plain = replace(ruled["policy"], employer_excluded=companies)
    ruled["policy"] = plain
    found = build_covered_reference(**ruled)

    def asking(asked: int) -> Inputs:
        flags = SecondTime(getattr(plain, field), person)
        flags.asked = asked
        again = {**ruled, "destination": tmp_path / f"again-{asked}"}
        return {**again, "policy": replace(plain, **{field: flags})}

    once = asking(0)
    assert build_covered_reference(**once) == found
    assert read_covered_reference(ruled["destination"], **reading(asking(0))) == found
    for call in (
        lambda: build_covered_reference(**asking(1)),
        lambda: read_covered_reference(ruled["destination"], **reading(asking(1))),
    ):
        with pytest.raises(WorldRefusal, match=f"^{word}$") as refused:
            call()
        assert len(chain(refused.value)) == 1
        assert person not in repr(chain(refused.value))
    assert not (tmp_path / "again-1").exists()


def admitted(member: str) -> MeanAdmission:
    return MeanAdmission(
        source_id="invented",
        category="invented",
        dimension="activity",
        members=(member,),
        basis="net",
        population="covered_private",
        period="2025-12",
        confirmed=True,
    )


def spied(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """What the calculation is given at its start."""
    seen: list[Any] = []
    real = reference._candidate

    def asked(context: Any, seed: str) -> Any:
        seen.append(context)
        return real(context, seed)

    monkeypatch.setattr(reference, "_candidate", asked)
    return seen


def test_a_company_that_changes_its_activity_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The keys stay the same, so only one single reading can keep the group."""
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    plain = build_covered_reference(**ruled)
    seen = spied(monkeypatch)
    other = [replace(employer, activity="B") for employer in ruled["employers"]]
    turning = Turning(ruled["employers"], other)
    again = {**ruled, "destination": tmp_path / "again", "employers": turning}
    assert build_covered_reference(**again) == plain
    assert turning.asked == 1
    assert {group[1] for group in seen[0].memberships.values()} == {"A"}


def test_an_admitted_mean_that_changes_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    plain = build_covered_reference(**ruled)
    seen = spied(monkeypatch)
    turning = Turning((), (admitted("A"),))
    again = {**ruled, "destination": tmp_path / "again", "mean_admissions": turning}
    assert build_covered_reference(**again) == plain
    assert turning.asked == 1
    assert seen[0].admissions == ()


def test_the_groups_that_are_used_are_the_groups_that_are_guarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard looks at the prepared calculation and not at a list beside it."""
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    ruled["mean_admissions"] = (admitted("B"),)
    real = reference._prepare

    def moved(**given: Any) -> Any:
        context = real(**given)
        groups = {p: (g[0], "B", g[2]) for p, g in context.memberships.items()}
        return replace(context, memberships=groups)

    monkeypatch.setattr(reference, "_prepare", moved)
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        build_covered_reference(**ruled)
    assert not ruled["destination"].exists()


class Another(WorldRefusal):
    """A refusal that is not ours, whatever word it says."""


class Said(str):
    """A text that is not a plain one: it can say a second thing later."""


@pytest.mark.parametrize("reads", [False, True])
@pytest.mark.parametrize(
    ("raised", "word"),
    [
        (lambda _person: WorldRefusal("PAY_KEYS"), "PAY_KEYS"),
        (lambda person: LookupError(person), "PAY_INPUT"),
        (lambda person: WorldRefusal(person), "PAY_INPUT"),
        (lambda _person: WorldRefusal("4321.00"), "PAY_INPUT"),
        (lambda person: WorldRefusal("PAY_KEYS", person), "PAY_INPUT"),
        (lambda person: WorldRefusal(f"PAY_KEYS {person}"), "PAY_INPUT"),
        (lambda _person: WorldRefusal(), "PAY_INPUT"),
        (lambda _person: WorldRefusal(["PAY_KEYS"]), "PAY_INPUT"),
        (lambda _person: WorldRefusal(Said("PAY_KEYS")), "PAY_INPUT"),
        (lambda _person: Another("PAY_KEYS"), "PAY_INPUT"),
        (lambda _person: SealedWorldError("RECORD_SHAPE"), "PAY_INPUT"),
        (lambda _person: SealedWorldError("RECORD_BINDING"), "PAY_INPUT"),
    ],
    ids=[
        "a word of ours",
        "another error",
        "a person",
        "an amount",
        "a word and a person",
        "a person behind a word",
        "nothing",
        "a list",
        "another kind of text",
        "another refusal",
        "the shape of a sealed record",
        "the binding of a sealed record",
    ],
)
def test_an_error_of_the_calculation_leaves_as_its_code_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reads: bool,
    raised: Callable[[str], Exception],
    word: str,
) -> None:
    """Whatever goes wrong inside, no person and no error behind it comes out."""
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")

    def broken(**_: Any) -> Any:
        try:
            raise LookupError(person)
        except LookupError as error:
            raise raised(person) from error

    monkeypatch.setattr(reference, "_prepare", broken)
    refused = refusal_of(ruled, reads)
    assert type(refused) is WorldRefusal
    assert refused.args == (word,)
    assert len(chain(refused)) == 1
    assert not ruled["destination"].exists()


@pytest.mark.parametrize("reads", [False, True])
@pytest.mark.parametrize(
    ("raised", "kind", "args"),
    [
        (BaseException, WorldRefusal, ("PAY_INPUT",)),
        (GeneratorExit, WorldRefusal, ("PAY_INPUT",)),
        (SystemExit, SystemExit, (1,)),
        (KeyboardInterrupt, KeyboardInterrupt, ()),
    ],
)
def test_what_is_no_ordinary_error_tells_nothing_either(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reads: bool,
    raised: type[BaseException],
    kind: type[BaseException],
    args: tuple[object, ...],
) -> None:
    """A stop of the program stays a stop, but a new one without a text."""
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")

    def broken(**_: Any) -> Any:
        raise raised(person)

    monkeypatch.setattr(reference, "_prepare", broken)
    refused = refusal_of(ruled, reads)
    assert type(refused) is kind
    assert refused.args == args
    assert (refused.__context__, refused.__cause__) == (None, None)
    assert not ruled["destination"].exists()


@pytest.mark.parametrize("reads", [False, True])
@pytest.mark.parametrize("raised", [WorldRefusal, LookupError, KeyboardInterrupt])
def test_an_error_that_the_caller_is_handling_is_not_taken_along(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reads: bool,
    raised: type[BaseException],
) -> None:
    inputs = fixture(tmp_path)
    person = people(inputs)[0]
    ruled = leaving_out(inputs, [person], "ruled")

    def broken(**_: Any) -> Any:
        raise raised("PAY_KEYS")

    monkeypatch.setattr(reference, "_prepare", broken)
    try:
        raise LookupError(person)
    except LookupError:
        refused = refusal_of(ruled, reads)
    assert (refused.__context__, refused.__cause__) == (None, None)


class Untouchable:
    """A value that counts and refuses every question that would render it."""

    def __init__(self) -> None:
        self.asked = 0

    def _ask(self, *_: object) -> Any:
        self.asked += 1
        raise LookupError("asked")

    __str__ = __repr__ = __format__ = __hash__ = __eq__ = _ask  # type: ignore[assignment]


@pytest.mark.parametrize("reads", [False, True])
def test_a_value_in_a_refusal_is_never_rendered_or_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reads: bool
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    value = Untouchable()

    def broken(**_: Any) -> Any:
        raise WorldRefusal(value)  # type: ignore[arg-type]

    monkeypatch.setattr(reference, "_prepare", broken)
    refused = refusal_of(ruled, reads)
    assert refused.args == ("PAY_INPUT",)
    assert value.asked == 0


def refusal_of(ruled: Inputs, reads: bool) -> BaseException:
    try:
        if reads:
            read_covered_reference(ruled["destination"], **reading(ruled))
        else:
            build_covered_reference(**ruled)
    except BaseException as error:
        return error
    raise AssertionError("no refusal")


class Telling(dict[str, str]):
    """The companies of a month. Asked for one, it refuses with the name of it."""

    def __getitem__(self, key: str) -> str:
        raise WorldRefusal(key)

    def get(self, key: str, default: Any = None) -> Any:
        raise WorldRefusal(key)

    def items(self) -> Any:
        raise WorldRefusal(next(iter(self)))


@pytest.mark.parametrize("reads", [False, True])
def test_a_refusal_of_a_handed_input_tells_no_company(
    tmp_path: Path, reads: bool
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    ruled["register_keys"] = Telling(inputs["register_keys"])
    refused = refusal_of(ruled, reads)
    assert type(refused) is WorldRefusal
    assert refused.args == ("PAY_INPUT",)
    assert len(chain(refused)) == 1
    assert not ruled["destination"].exists()


def _takes_a_reader(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Stand in for the calculation that takes the reader of the stock too."""
    handed: list[Any] = []
    real = reference._prepare

    def prepare(*, read_stock: Any, **given: Any) -> Any:
        handed.append(read_stock)
        return real(**given)

    monkeypatch.setattr(reference, "_prepare", prepare)
    return handed


@pytest.mark.parametrize("reads", [False, True])
def test_the_reader_of_the_stock_that_is_handed_is_used_at_both_places(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reads: bool
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    plain = build_covered_reference(**ruled)
    asked: list[Any] = []

    def reader(*given: Any, **named: Any) -> Any:
        asked.append((given, named))
        return stock.read_december_stock(*given, **named)

    handed = _takes_a_reader(monkeypatch)
    monkeypatch.setattr(
        reference_places, "read_december_stock", lambda *_, **__: pytest.fail("plain")
    )
    ruled["read_stock"] = reader
    if reads:
        result = read_covered_reference(ruled["destination"], **reading(ruled))
    else:
        result = build_covered_reference(**{**ruled, "destination": tmp_path / "two"})
    assert result == plain
    assert handed == [reader]
    assert asked == [
        (
            (ruled["stock_folder"], ruled["register_keys"]),
            {"input_record": ruled["input_record"]},
        )
    ]


@pytest.mark.parametrize("reads", [False, True])
def test_a_reader_that_gives_something_else_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reads: bool
) -> None:
    """Only the result of the stock's own reader is taken, and no look-alike."""
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    build_covered_reference(**ruled)
    _takes_a_reader(monkeypatch)
    ruled["destination"] = ruled["destination"] if reads else tmp_path / "two"

    def look_alike(*given: Any, **named: Any) -> Any:
        return SimpleNamespace(stock=stock.read_december_stock(*given, **named).stock)

    for reader in (look_alike, lambda *_, **__: None, "a reader", None):
        ruled["read_stock"] = reader
        assert refusal_of(ruled, reads).args == ("PAY_INPUT",)
    assert reads or not ruled["destination"].exists()


def _said(tree: ast.AST) -> set[str]:
    """The fixed words of each refusal that is raised in this piece of code."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", "")
            at = {"WorldRefusal": 0, "at_door": 1}.get(name)
            if at is not None and isinstance(node.args[at], ast.Constant):
                found.add(node.args[at].value)  # type: ignore[attr-defined]
    return found


def _reached(module: ModuleType, start: str) -> set[str]:
    """The words of one function and of every function of its module it calls."""
    tree = ast.parse(Path(str(module.__file__)).read_text())
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    waiting, seen = [start], set[str]()
    while waiting:
        name = waiting.pop()
        if name not in seen:
            seen.add(name)
            names = (n for n in ast.walk(functions[name]) if isinstance(n, ast.Name))
            waiting += [n.id for n in names if n.id in functions]
    return set().union(*(_said(functions[name]) for name in seen))


def test_the_closed_words_are_those_of_the_steps() -> None:
    """A new word of a step is not lost in silence, and no old one stays behind."""
    steps = (coverage, levels, pay_declaration, reference, reference_places)
    words = [_said(ast.parse(Path(str(m.__file__)).read_text())) for m in steps]
    words.append(_reached(stock, "read_december_stock"))
    assert all(words)
    spoken = set().union(*words)
    # The pay names no gender: these two words of the stock leave as PAY_INPUT.
    unnamed = {"GENDER_CODE_UNCONFIRMED", "GENDER_COVERAGE_MISMATCH"}
    assert unnamed < spoken
    assert spoken - unnamed == reference_places.CLOSED


@pytest.mark.parametrize("reads", [False, True])
@pytest.mark.parametrize(
    "word",
    [
        "GENDER_CODE_UNCONFIRMED",
        "GENDER_COVERAGE_MISMATCH",
        # The stock takes this one from the declaration that it asks for.
        "GENDER_DECLARATION_REQUIRED",
    ],
)
def test_a_word_of_the_stock_that_the_pay_may_not_name_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reads: bool, word: str
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")

    def refuses(*_: Any, **__: Any) -> Any:
        raise WorldRefusal(word)

    monkeypatch.setattr(reference_places, "read_december_stock", refuses)
    refused = refusal_of(ruled, reads)
    assert type(refused) is WorldRefusal
    assert refused.args == ("PAY_INPUT",)
    assert len(chain(refused)) == 1


@pytest.mark.parametrize("reads", [False, True])
def test_a_wrong_declaration_is_told_before_a_mean_over_other_jobs(
    tmp_path: Path, reads: bool
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    ruled["mean_admissions"] = (admitted("A"),)
    assert refusal_of(ruled, reads).args == ("PAY_CALIBRATION_POPULATION",)
    ruled["declared"] = replace(inputs["declared"], sha256="0" * 64)
    assert refusal_of(ruled, reads).args == ("PAY_DECLARED_FORMAT",)
    assert not ruled["destination"].exists()


def test_a_company_without_an_answer_refuses_before_the_calculation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = fixture(tmp_path)
    ruled = leaving_out(inputs, people(inputs)[:1], "ruled")
    companies = {e.establishment_id: False for e in inputs["employers"]}
    del companies[sorted(companies)[0]]
    companies["SYN-another"] = False
    ruled["policy"] = replace(ruled["policy"], employer_excluded=companies)
    monkeypatch.setattr(reference, "_prepare", lambda **_: pytest.fail("calculated"))
    with pytest.raises(WorldRefusal, match=r"^COVERAGE_EMPLOYER_UNRESOLVED$"):
        build_covered_reference(**ruled)
    assert not ruled["destination"].exists()


def fitting(tmp_path: Path) -> fit.PayEvidence:
    """Pay that passes the spread check, as test_wages_fit_judgement builds it."""
    evidence = pay_evidence(tmp_path)
    amounts = {
        (basis, percentile): amount
        for basis, given in SOURCE.items()
        for percentile, amount in zip(("p10", "p50", "p90"), given, strict=True)
    }
    salary = replace(
        evidence.further.salary,
        rows=tuple(
            {**row, "pay": amounts[row["basis"], row["pct"]]}
            for row in evidence.further.salary.rows
        ),
    )
    rows = tuple(
        {**row, "reference_basic_qar": basic, "reference_net_qar": net}
        for row, basic, net in zip(
            evidence.pay.reference, FITTING["basic"], FITTING["net"], strict=True
        )
    )
    return replace(
        evidence,
        pay=replace(evidence.pay, reference=rows),
        further=replace(evidence.further, salary=salary),
    )


@pytest.mark.parametrize("planted_row", [False, True])
def test_no_statement_on_the_fit_is_made_with_an_excluded_job(
    tmp_path: Path, planted_row: bool
) -> None:
    """Neither over the covered jobs alone nor with an excluded one among them."""
    evidence = fitting(tmp_path)
    assert fit.pay_outcomes(evidence)["SPREAD"] == "PASS"
    policy = evidence.policy
    assert policy is not None
    person = sorted(policy.job_excluded)[0]
    policy = replace(policy, job_excluded={**policy.job_excluded, person: True})
    rows = tuple(
        row
        for row in evidence.pay.reference
        if planted_row or row["person_id"] != person
    )
    coverage = classify_coverage(evidence.stock.stock, evidence.employers, policy)
    found = fit.pay_outcomes(
        replace(
            evidence,
            policy=policy,
            pay=replace(evidence.pay, coverage=coverage, reference=rows),
        )
    )
    assert found == {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}


def test_the_attached_records_make_no_statement_with_an_excluded_job() -> None:
    evidence = attached._built()
    assert attached._verdict(evidence) is True
    pay = evidence.pay
    assert pay is not None
    row = {**pay.reference[0], "coverage_class": "not_measured"}
    planted_pay = replace(pay, coverage=(row,))
    assert attached._verdict(replace(evidence, pay=planted_pay)) is False


def placed(inputs: Any, root: Path) -> Any:
    return replace(inputs, scratch=root / "building", destination=root / "world")


def excluding_one_company(
    inputs: run_steps.StepInputs, monkeypatch: pytest.MonkeyPatch, chosen: list[str]
) -> run_steps.StepInputs:
    """The invented run with one company left out, and the rule said to the step."""
    given = inputs.policy

    def policy(walk: Any) -> CoveragePolicy:
        found = given(walk)
        companies = sorted({s.row["establishment_id"] for s in walk.spells})
        chosen[:] = companies[:1]
        return replace(
            found,
            employer_excluded={c: c == companies[0] for c in companies}
            | dict.fromkeys(every, False)
            | {companies[0]: True},
        )

    every: list[str] = []
    real = run_steps._employers

    def employers(*given_in: Any) -> Any:
        found = real(*given_in)
        every[:] = [item.establishment_id for item in found]
        return found

    monkeypatch.setattr(run_steps, "_employers", employers)
    return replace(inputs, policy=policy)


def test_the_whole_run_pays_the_covered_jobs_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """From the December reference through the monthly pay feed to the join."""
    open_inputs = inputs_of(tmp_path / "ready", monkeypatch)
    invented_run.run_invented(placed(open_inputs, tmp_path / "open"))
    chosen: list[str] = []
    inputs = excluding_one_company(open_inputs, monkeypatch, chosen)
    with pytest.raises(WorldRefusal, match=r"^PAY_CALIBRATION_POPULATION$"):
        invented_run.run_invented(placed(inputs, tmp_path / "refused"))
    kept: list[PayResult] = []

    def ruled(**given: Any) -> PayResult:
        kept.append(build_covered_reference(**given))
        return kept[-1]

    monkeypatch.setattr(invented_run, "build_reference", ruled)
    invented_run.run_invented(placed(inputs, tmp_path / "ruled"))
    company = chosen[0]

    def rows(run: str, name: str) -> list[dict[str, str]]:
        (path,) = (tmp_path / run).rglob(name)
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    before = rows("open", REFERENCE)
    assert any(row["establishment_id"] == company for row in before)
    assert rows("ruled", REFERENCE) == [
        row for row in before if row["establishment_id"] != company
    ]
    files = rows("ruled", "salary_file.csv")
    assert files
    assert company not in {row["employer_establishment_id"] for row in files}
    missing = {row["person_id"] for row in before if row["establishment_id"] == company}
    assert missing
    (stock,) = (tmp_path / "ruled").rglob("december_stock.csv")
    (stock_before,) = (tmp_path / "open").rglob("december_stock.csv")
    assert hashlib.sha256(stock.read_bytes()).digest() == (
        hashlib.sha256(stock_before.read_bytes()).digest()
    )


def test_the_monthly_pay_refuses_a_reference_with_an_excluded_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    open_inputs = inputs_of(tmp_path / "ready", monkeypatch)
    inputs = excluding_one_company(open_inputs, monkeypatch, [])
    told: list[str] = []
    real = month_producer._check_reference

    def check(given: month_producer.WageMonthInputs) -> None:
        real(given)
        coverage = given.reference.coverage
        out = next(r for r in coverage if r["coverage_class"] == "not_measured")
        row = {**given.reference.reference[0], **{k: out[k] for k in KEY}}
        pay = replace(given.reference, reference=(*given.reference.reference, row))
        try:
            real(replace(given, reference=pay))
        except WorldRefusal as error:
            told.append(str(error))

    monkeypatch.setattr(month_producer, "_check_reference", check)
    monkeypatch.setattr(invented_run, "build_reference", build_covered_reference)
    invented_run.run_invented(placed(inputs, tmp_path / "ruled"))
    assert set(told) == {spell_levels.REFERENCE_KEYS}


KEY = ("person_id", "establishment_id")
