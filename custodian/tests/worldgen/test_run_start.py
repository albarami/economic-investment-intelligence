"""The start of a run refuses a file that its identity does not name (OI-622)."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from custodian.tests.worldgen.join_sources import (
    Sources,
    _digest,
    opened_inventory,
    read_identity,
    read_sources,
    watch_inputs,
    write_sources,
)

from eii_custodian.worldgen import run_start
from eii_custodian.worldgen.employment.stock import schema_path
from eii_custodian.worldgen.input_record import UnsignedInputRecord, to_bytes
from eii_custodian.worldgen.run_start import ReadPlaces, start_steps
from eii_custodian.worldgen.sealed import SealedWorldError, canonical, sha256

IN = "/world/inputs/"
CHANGED = "RECORD_OPENED_CHANGED"


def _with_cells(record: UnsignedInputRecord, cells: Path) -> UnsignedInputRecord:
    """The same invented identity, which names the catalogue of cells as well."""
    document = json.loads(to_bytes(record))
    document["public_files"].append([IN + cells.name, _digest(cells)])
    document["public_files"].sort()
    del document["build_identity_sha256"]
    document["build_identity_sha256"] = sha256(canonical(document))
    return UnsignedInputRecord(canonical(document), roots=frozenset({"world"}))


class _Case:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.sources: Sources = write_sources(root / "SYN-inputs")
        folder = self.sources.root
        self.cells = folder / "cells.csv"
        self.cells.write_bytes(b"SYN cells\n")
        self.record = _with_cells(read_identity(self.sources), self.cells)
        tables = self.sources.bundle.relative_to(folder).as_posix()
        self.places = ReadPlaces(
            register_manifest=IN + tables + "/manifest.json",
            register_pin=IN + self.sources.pin.relative_to(folder).as_posix(),
            register_companies=IN + tables + "/tables/pub_register_company.parquet",
            activity_map=IN + self.sources.activity.name,
            size_mapping=IN + "bands.csv",
            cell_catalogue=IN + self.cells.name,
            wage_offers=(),
        )
        self.root = root / "SYN-run"
        self.called: list[object] = []
        monkeypatch.setattr(
            run_start, "run_steps", lambda *handed: self.called.append(handed)
        )

    def inventory(self) -> tuple[tuple[str, str], ...]:
        """What the real readers open now, with the two files that a step opens."""
        with watch_inputs() as opened:
            read_sources(self.sources, record=self.record)
        return opened_inventory(
            self.sources,
            {
                *opened,
                self.cells.resolve(),
                schema_path().resolve(),
            },
        )

    def inputs(self, **changes: object) -> SimpleNamespace:
        read = read_sources(self.sources, record=self.record)
        return SimpleNamespace(
            **{**vars(read), "cell_catalogue": self.cells, "pay": {}, **changes}
        )

    def refused(self, inputs: SimpleNamespace, opened: object, word: str) -> None:
        with pytest.raises(SealedWorldError, match=rf"^{word}$") as caught:
            start_steps(inputs, opened, self.places, self.root)
        assert caught.value.__cause__ is None and caught.value.__context__ is None
        assert self.called == [] and not self.root.exists()


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Case:
    return _Case(tmp_path, monkeypatch)


def _second_map(case: _Case) -> None:
    """Another valid map that gives the same companies the same sections."""
    case.sources.activity.write_text(
        json.dumps({" SYN crop ": "A", "SYN mineral": "B"}, sort_keys=True)
    )


def test_the_named_files_start_the_steps_once(case: _Case) -> None:
    inputs, opened = case.inputs(), case.inventory()
    start_steps(inputs, opened, case.places, case.root)
    assert case.called == [(inputs, case.root)]


def test_a_second_valid_map_under_the_first_identity_is_refused(case: _Case) -> None:
    first = case.inputs().registers.rows
    _second_map(case)
    inputs = case.inputs()
    assert inputs.registers.rows == first  # no later step can see the difference
    case.refused(inputs, case.inventory(), CHANGED)


def test_an_inventory_that_hides_the_second_map_is_refused(case: _Case) -> None:
    """The list names the first map, yet the reader had read the second one."""
    first = case.inventory()
    _second_map(case)
    case.refused(case.inputs(), first, CHANGED)


@pytest.mark.parametrize("change", ["missing", "extra"])
def test_an_inventory_that_is_not_whole_is_refused(case: _Case, change: str) -> None:
    opened = case.inventory()
    opened = opened[1:] if change == "missing" else (*opened, (IN + "x", "a" * 64))
    case.refused(case.inputs(), opened, f"RECORD_OPENED_{change.upper()}")


@pytest.mark.parametrize(
    "name", ["manifest", "pin", "pub_register_company", "activity_map"]
)
def test_each_sum_of_the_register_reader_is_compared(case: _Case, name: str) -> None:
    opened, inputs = case.inventory(), case.inputs()
    sums = {**inputs.registers.hashes, name: "b" * 64}
    inputs.registers = replace(inputs.registers, hashes=sums)
    case.refused(inputs, opened, CHANGED)


@pytest.mark.parametrize("name", ["size_mapping", "cell_catalogue"])
def test_a_file_that_a_step_opens_later_is_compared(case: _Case, name: str) -> None:
    opened, other = case.inventory(), case.sources.root.parent / "SYN-other.csv"
    other.write_bytes(b"SYN other\n")
    case.refused(case.inputs(**{name: other}), opened, CHANGED)


@pytest.mark.parametrize(
    "name", ["manifest", "pin", "pub_register_company", "activity_map"]
)
def test_a_sum_that_the_register_reader_lacks_is_refused(
    case: _Case, name: str
) -> None:
    opened, inputs = case.inventory(), case.inputs()
    sums = {key: kept for key, kept in inputs.registers.hashes.items() if key != name}
    inputs.registers = replace(inputs.registers, hashes=sums)
    case.refused(inputs, opened, CHANGED)


def _offer(sha256: str) -> SimpleNamespace:
    return SimpleNamespace(chain=SimpleNamespace(sha256=sha256))


def _two_offers(case: _Case) -> list[SimpleNamespace]:
    """Two named files stand for the two offers; the start compares, and no more."""
    bands, cells = case.places.size_mapping, case.places.cell_catalogue
    case.places = replace(case.places, wage_offers=(bands, cells))
    return [
        _offer(_digest(case.sources.root / "bands.csv")),
        _offer(_digest(case.cells)),
    ]


def test_the_files_of_the_wage_offers_are_named_one_by_one(case: _Case) -> None:
    inputs = case.inputs(pay={"offers": tuple(_two_offers(case))})
    start_steps(inputs, case.inventory(), case.places, case.root)
    assert case.called == [(inputs, case.root)]


@pytest.mark.parametrize("left", [0, 1])
def test_an_offer_too_few_is_refused(case: _Case, left: int) -> None:
    offers = tuple(_two_offers(case)[:left])
    case.refused(case.inputs(pay={"offers": offers}), case.inventory(), CHANGED)


@pytest.mark.parametrize("more", [0, 1], ids=["the first again", "the second again"])
def test_an_offer_too_many_is_refused(case: _Case, more: int) -> None:
    """The offers that have a place are all right; the one beyond them has none."""
    offers = _two_offers(case)
    handed = (*offers, offers[more])
    case.refused(case.inputs(pay={"offers": handed}), case.inventory(), CHANGED)


@pytest.mark.parametrize(
    "order", [(1, 0), (0, 0), (1, 1)], ids=["exchanged", "first twice", "second twice"]
)
def test_each_offer_is_compared_at_its_own_place(
    case: _Case, order: tuple[int, int]
) -> None:
    offers = _two_offers(case)
    handed = tuple(offers[place] for place in order)
    case.refused(case.inputs(pay={"offers": handed}), case.inventory(), CHANGED)


def test_the_steps_get_the_offers_that_were_compared(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The caller changes its list and its pay after the start let them in."""
    offers = _two_offers(case)
    given, wanted = list(offers), tuple(offers)
    pay: dict[str, object] = {"offers": given, "other": "SYN"}
    seen = []

    def steps(inputs: SimpleNamespace, _root: Path) -> None:
        given.append(_offer("d" * 64))
        pay["offers"], pay["more"] = (), "SYN"
        seen.append(dict(**inputs.pay))
        with pytest.raises(TypeError):
            inputs.pay["offers"] = ()

    monkeypatch.setattr(run_start, "run_steps", steps)
    start_steps(case.inputs(pay=pay), case.inventory(), case.places, case.root)
    assert seen == [{"offers": wanted, "other": "SYN"}]
    assert type(seen[0]["offers"]) is tuple


def test_a_list_that_changes_while_it_is_compared_is_nothing_to_the_start(
    case: _Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What is compared is the copy that goes on, and not the list of the caller."""
    offers, real = _two_offers(case), run_start.check_opened
    given = list(offers)

    def checking(*handed: object) -> None:
        given[:] = [_offer("d" * 64)]
        real(*handed)  # type: ignore[arg-type]

    monkeypatch.setattr(run_start, "check_opened", checking)
    start_steps(
        case.inputs(pay={"offers": given}), case.inventory(), case.places, case.root
    )
    assert case.called[0][0].pay["offers"] == tuple(offers)  # type: ignore[index]


def test_a_pay_without_offers_goes_on_without_them(case: _Case) -> None:
    inputs = case.inputs(pay={"other": "SYN"})
    start_steps(inputs, case.inventory(), case.places, case.root)
    assert case.called == [(inputs, case.root)]


@pytest.mark.parametrize(
    "pay", [[], [("offers", ())], None], ids=["empty list", "list of pairs", "nothing"]
)
def test_a_pay_that_is_no_mapping_is_refused(case: _Case, pay: object) -> None:
    """A copy would turn such a list into a mapping; the door says no before it copies."""
    case.refused(case.inputs(pay=pay), case.inventory(), "RECORD_SHAPE")


@pytest.mark.parametrize("sha256", ["d" * 64, None])
def test_a_wage_offer_that_the_record_does_not_name_is_refused(
    case: _Case, sha256: str
) -> None:
    case.places = replace(case.places, wage_offers=(IN + "not-named.csv",))
    inputs = case.inputs(pay={"offers": (_offer(sha256),)})
    case.refused(inputs, case.inventory(), CHANGED)


@pytest.mark.parametrize("name", ["size_mapping", "cell_catalogue"])
def test_a_path_that_is_no_path_is_a_closed_refusal(case: _Case, name: str) -> None:
    broken = case.root / "SYN\0cells"
    case.refused(case.inputs(**{name: broken}), case.inventory(), CHANGED)


def test_a_record_without_a_group_list_is_refused(case: _Case) -> None:
    opened = case.inventory()
    document = json.loads(to_bytes(case.record))
    place = document["group_list"][0]
    document["group_list"] = "absent"
    del document["build_identity_sha256"]
    document["build_identity_sha256"] = sha256(canonical(document))
    bare = UnsignedInputRecord(canonical(document), roots=frozenset({"world"}))
    inputs = case.inputs()
    inputs.input_record = bare
    inputs.groups = replace(inputs.groups, sha256="b")  # a letter of the word
    case.refused(inputs, tuple(row for row in opened if row[0] != place), CHANGED)


def test_a_file_that_is_gone_is_a_closed_refusal(case: _Case) -> None:
    """Neither its name nor a place that the record lacks makes it equal."""
    opened = case.inventory()
    case.places = replace(case.places, cell_catalogue=IN + "not-named.csv")
    case.refused(case.inputs(cell_catalogue=case.root / "gone.csv"), opened, CHANGED)


def test_the_group_list_is_compared(case: _Case) -> None:
    opened, inputs = case.inventory(), case.inputs()
    inputs.groups = replace(inputs.groups, sha256="c" * 64)
    case.refused(inputs, opened, CHANGED)


def test_two_places_that_are_exchanged_are_refused(case: _Case) -> None:
    """A sum counts at its own place, not anywhere in the record."""
    places = case.places
    case.places = replace(
        places, size_mapping=places.activity_map, activity_map=places.size_mapping
    )
    case.refused(case.inputs(), case.inventory(), CHANGED)


def test_another_seed_than_that_of_the_identity_is_refused(case: _Case) -> None:
    case.refused(case.inputs(seed="SYN-418"), case.inventory(), "RECORD_BINDING")


@pytest.mark.parametrize("field", ["record", "places"])
def test_a_lookalike_is_refused(case: _Case, field: str) -> None:
    opened, inputs = case.inventory(), case.inputs()
    if field == "record":
        inputs.input_record = SimpleNamespace(_body=to_bytes(case.record))
    else:
        case.places = SimpleNamespace(**asdict(case.places))
    case.refused(inputs, opened, "RECORD_SHAPE")
