"""Invented scenarios only: the commitment file is made by tested code."""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import date, datetime
from inspect import Parameter, signature
from itertools import product
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import (
    EXCLUDED_CELLS,
    FRAME_CELLS,
    SCHEMA_PATH,
    canonical,
    digest,
    scenario,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import commit_scenarios
from eii_custodian.worldgen.commit_scenarios import commitment_file
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.history import FrozenSpecs, SpecFile
from eii_custodian.worldgen.scenario import VERSION, WORLDS, admit_scenario
from eii_custodian.worldgen.sealed import SealedWorldError, sha256

ROOT = repository_root(Path(__file__))
MODULE = ROOT / "custodian/src/eii_custodian/worldgen/commit_scenarios.py"
WRITTEN = {
    "W0": date(2026, 11, 19),
    "W1": date(2026, 11, 20),
    "W2": date(2026, 11, 21),
}
SEEDS = {"W0": "SYN-SEED-A", "W1": "SYN-SEED-B", "W2": "SYN-SEED-C"}
LABELS = {"W0": "SYN-CANARY-A", "W1": "SYN-CANARY-B", "W2": "SYN-CANARY-C"}
MARKERS = {
    "W0": "CANARY-012345678A",
    "W1": "CANARY-012345678B",
    "W2": "CANARY-012345678C",
}
PAYS = {"W0": "9876.54", "W1": "8765.43", "W2": "7654.32"}
INDICATORS = {"W0": "resident_pay", "W1": "worker_pay", "W2": "pay_mix"}
CACHE = "a" * 64


def specifications() -> FrozenSpecs:
    return FrozenSpecs(
        "a" * 40,
        (
            SpecFile(
                SCHEMA_PATH, digest((ROOT / SCHEMA_PATH).read_bytes()), "b" * 40, ()
            ),
        ),
    )


def world_document(world: str) -> dict[str, object]:
    document = scenario()
    document["world"] = world
    document["seed"] = SEEDS[world]
    plants = document["plants"]
    assert isinstance(plants, list)
    for plant in plants:
        assert isinstance(plant, dict)
        if plant["kind"] in {"truth", "trap"}:
            plant["indicator"] = INDICATORS[world]
        if plant["kind"] == "canary":
            plant["label"] = LABELS[world]
            plant["marker"] = MARKERS[world]
            plant["exact_pay"] = PAYS[world]
    return document


def world_bodies() -> dict[str, bytes]:
    return {world: canonical(world_document(world)) for world in WORLDS}


def make(**changes: object) -> bytes:
    args: dict[str, object] = dict(
        bodies=world_bodies(),
        written_on=dict(WRITTEN),
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
        public_cache_sha256=CACHE,
    )
    args.update(changes)
    return commitment_file(ROOT, specifications(), **args)  # type: ignore[arg-type]


def _shown(error: BaseException) -> str:
    parts = [str(error), repr(error), str(getattr(error, "args", ()))]
    cause = error.__cause__
    context = error.__context__
    if cause is not None:
        parts.extend([str(cause), repr(cause), str(getattr(cause, "args", ()))])
    if context is not None:
        parts.extend([str(context), repr(context), str(getattr(context, "args", ()))])
    return "\n".join(parts)


def leak_words() -> tuple[str, ...]:
    words = [
        "syn-cell-a",
        "syn-cell-b",
        "syn-cell-c",
        "syn-cell-d",
        *LABELS.values(),
        *MARKERS.values(),
        *PAYS.values(),
        *INDICATORS.values(),
        *SEEDS.values(),
        SCHEMA_PATH,
        "evals/sealed/commitments.json",
    ]
    return tuple(words)


def assert_closed(error: BaseException, code: str) -> None:
    assert isinstance(error, SealedWorldError)
    assert isinstance(error, WorldRefusal)
    assert str(error) == code
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    shown = _shown(error)
    for token in leak_words():
        assert token not in shown


def refuse_with(code: str, **changes: object) -> None:
    with pytest.raises(SealedWorldError, match=rf"^{code}$") as caught:
        make(**changes)
    assert_closed(caught.value, code)


def expected_bytes(bodies: dict[str, bytes], written_on: dict[str, date]) -> bytes:
    """Rows of the invented fixture, hashed and written by the test helpers."""
    rows = [
        {
            "world": world,
            "seed": SEEDS[world],
            "date": written_on[world].isoformat(),
            "plaintext_sha256": digest(bodies[world]),
        }
        for world in ("W0", "W1", "W2")
    ]
    return canonical({"schema_version": VERSION, "worlds": rows})


def test_commitment_file_signature_is_keyword_only() -> None:
    parameters = signature(commitment_file).parameters
    assert parameters["root"].kind is Parameter.POSITIONAL_OR_KEYWORD
    assert parameters["specifications"].kind is Parameter.POSITIONAL_OR_KEYWORD
    for name in (
        "bodies",
        "written_on",
        "frame_cells",
        "excluded_cells",
        "public_cache_sha256",
    ):
        assert parameters[name].kind is Parameter.KEYWORD_ONLY
        assert parameters[name].default is Parameter.empty


def test_three_worlds_give_canonical_bytes_the_reader_admits() -> None:
    bodies = world_bodies()
    made = make()
    assert made == expected_bytes(bodies, WRITTEN)
    document = json.loads(made)
    assert document["schema_version"] == VERSION
    assert [row["world"] for row in document["worlds"]] == list(WORLDS)
    assert [row["seed"] for row in document["worlds"]] == [
        SEEDS[world] for world in WORLDS
    ]
    for world in WORLDS:
        admitted = admit_scenario(
            ROOT,
            specifications(),
            body=bodies[world],
            commitment_body=made,
            world=world,
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256=CACHE,
        )
        assert admitted.world == world
        assert admitted.seed == SEEDS[world]
        assert admitted.plaintext_sha256 == sha256(bodies[world])


def test_world_and_seed_come_from_the_scenario_bytes() -> None:
    bodies = world_bodies()
    made = json.loads(make())
    for row, world in zip(made["worlds"], WORLDS, strict=True):
        source = json.loads(bodies[world])
        assert row["world"] == source["world"]
        assert row["seed"] == source["seed"]
        assert set(row) == {"world", "seed", "date", "plaintext_sha256"}


def test_result_holds_no_cell_label_marker_pay_or_indicator() -> None:
    made = make()
    text = made.decode("ascii")
    for token in (
        "syn-cell-a",
        "syn-cell-b",
        "syn-cell-c",
        "syn-cell-d",
        *LABELS.values(),
        *MARKERS.values(),
        *PAYS.values(),
        *INDICATORS.values(),
        "plants",
        "canary",
        "presence",
    ):
        assert token not in text
    for world in WORLDS:
        assert world.encode() in made
        assert SEEDS[world].encode() in made
        assert WRITTEN[world].isoformat().encode() in made
        assert sha256(world_bodies()[world]).encode() in made


def test_mapping_order_does_not_change_the_bytes() -> None:
    bodies = world_bodies()
    reversed_bodies = {world: bodies[world] for world in reversed(WORLDS)}
    reversed_dates = {world: WRITTEN[world] for world in reversed(WORLDS)}
    first = make()
    second = make(bodies=reversed_bodies, written_on=reversed_dates)
    assert first == second
    assert first == make()


def test_one_changed_byte_changes_only_that_hash() -> None:
    bodies = world_bodies()
    original = json.loads(make())
    changed_document = world_document("W1")
    changed_document["seed"] = "SYN-SEED-D"
    bodies["W1"] = canonical(changed_document)
    changed = json.loads(make(bodies=bodies))
    assert (
        changed["worlds"][0]["plaintext_sha256"]
        == original["worlds"][0]["plaintext_sha256"]
    )
    assert (
        changed["worlds"][2]["plaintext_sha256"]
        == original["worlds"][2]["plaintext_sha256"]
    )
    assert (
        changed["worlds"][1]["plaintext_sha256"]
        != original["worlds"][1]["plaintext_sha256"]
    )
    assert changed["worlds"][1]["plaintext_sha256"] == sha256(bodies["W1"])
    assert changed["worlds"][1]["seed"] == "SYN-SEED-D"


def test_the_hash_is_that_of_the_bytes_as_they_were_written() -> None:
    bodies = world_bodies()
    bodies["W1"] = json.dumps(world_document("W1"), indent=2).encode("ascii") + b"\n"
    row = json.loads(make(bodies=bodies))["worlds"][1]
    assert row["plaintext_sha256"] == sha256(bodies["W1"])
    assert row["plaintext_sha256"] != sha256(world_bodies()["W1"])


def test_bodies_that_are_no_dict_refuse() -> None:
    refuse_with(
        "SCENARIO_COMMITMENT", bodies=[world_bodies()[world] for world in WORLDS]
    )


def test_written_on_that_is_no_dict_refuse() -> None:
    refuse_with(
        "SCENARIO_COMMITMENT",
        written_on=[WRITTEN[world] for world in WORLDS],
    )


def test_body_that_is_no_bytes_refuses() -> None:
    bodies = world_bodies()
    bodies["W0"] = bodies["W0"].decode("ascii")  # type: ignore[assignment]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


def test_missing_world_in_bodies_refuses() -> None:
    bodies = world_bodies()
    del bodies["W2"]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


def test_missing_world_in_written_on_refuses() -> None:
    written = dict(WRITTEN)
    del written["W1"]
    refuse_with("SCENARIO_COMMITMENT", written_on=written)


def test_fourth_world_in_bodies_refuses() -> None:
    bodies = world_bodies()
    bodies["W3"] = bodies["W0"]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


def test_fourth_world_in_written_on_refuses() -> None:
    written = dict(WRITTEN)
    written["W3"] = date(2026, 11, 22)
    refuse_with("SCENARIO_COMMITMENT", written_on=written)


def test_body_under_the_wrong_world_refuses() -> None:
    bodies = world_bodies()
    bodies["W0"] = bodies["W1"]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


def test_two_worlds_in_each_others_place_refuse() -> None:
    bodies = world_bodies()
    bodies["W0"], bodies["W1"] = bodies["W1"], bodies["W0"]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


@pytest.mark.parametrize("secrets", [LABELS, MARKERS])
@pytest.mark.parametrize(
    ("holder", "owner"),
    [(holder, owner) for holder in WORLDS for owner in WORLDS if holder != owner],
)
def test_a_seed_that_is_a_secret_of_another_world_refuses(
    holder: str, owner: str, secrets: dict[str, str]
) -> None:
    document = world_document(holder)
    document["seed"] = secrets[owner]
    bodies = world_bodies()
    bodies[holder] = canonical(document)
    refuse_with("SCENARIO_EGRESS", bodies=bodies)


PLANT_TEXTS = (
    ("truth", "cell"),
    ("truth", "indicator"),
    ("truth", "direction"),
    ("truth", "layer"),
    ("null", "kind"),
    ("canary", "predicate"),
)


@pytest.mark.parametrize(("kind", "field"), PLANT_TEXTS)
@pytest.mark.parametrize("shape", ["{}", "SYN-{}-A"])
@pytest.mark.parametrize(("holder", "owner"), list(product(WORLDS, WORLDS)))
def test_a_seed_that_holds_a_text_of_a_plant_refuses(
    holder: str, owner: str, shape: str, kind: str, field: str
) -> None:
    documents = {world: world_document(world) for world in WORLDS}
    plants = documents[owner]["plants"]
    assert isinstance(plants, list)
    if field == "indicator":
        assert INDICATORS[owner] not in (
            INDICATORS[world] for world in WORLDS if world != owner
        )
    (value, *_) = [plant[field] for plant in plants if plant["kind"] == kind]
    documents[holder]["seed"] = shape.format(value.upper())
    bodies = {world: canonical(documents[world]) for world in WORLDS}
    refuse_with("SCENARIO_EGRESS", bodies=bodies)


@pytest.mark.parametrize("field", ["label", "marker"])
def test_a_seed_that_holds_a_canary_in_small_letters_refuses(field: str) -> None:
    documents = {world: world_document(world) for world in WORLDS}
    plants = documents["W2"]["plants"]
    assert isinstance(plants, list)
    (canary, *_) = [plant for plant in plants if plant["kind"] == "canary"]
    documents["W0"]["seed"] = canary[field].lower()
    bodies = {world: canonical(documents[world]) for world in WORLDS}
    refuse_with("SCENARIO_EGRESS", bodies=bodies)


def test_a_seed_that_holds_a_cell_in_other_letters_refuses() -> None:
    documents = {world: world_document(world) for world in WORLDS}
    plants = documents["W2"]["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "SYN-CELL-UP"
    documents["W0"]["seed"] = "syn-cell-up"
    bodies = {world: canonical(documents[world]) for world in WORLDS}
    cells = FRAME_CELLS | {"SYN-CELL-UP"}
    refuse_with("SCENARIO_EGRESS", bodies=bodies, frame_cells=cells)


def banded(owner: str, band: list[str], holder: str, seed: str) -> dict[str, bytes]:
    documents = {world: world_document(world) for world in WORLDS}
    plants = documents[owner]["plants"]
    assert isinstance(plants, list)
    plants[0]["magnitude_band"] = band
    documents[holder]["seed"] = seed
    return {world: canonical(documents[world]) for world in WORLDS}


@pytest.mark.parametrize("bound", ["32107", "65413"])
@pytest.mark.parametrize(("holder", "owner"), list(product(WORLDS, WORLDS)))
def test_a_seed_that_holds_a_bound_of_a_band_refuses(
    holder: str, owner: str, bound: str
) -> None:
    bodies = banded(owner, ["32107", "65413"], holder, f"SYN-{bound}-{holder}")
    refuse_with("SCENARIO_EGRESS", bodies=bodies)


def test_one_digit_of_a_band_may_stand_in_a_seed() -> None:
    bodies = banded("W2", ["0", "1"], "W1", "SYN-1-B0")
    assert b"SYN-1-B0" in make(bodies=bodies)


def test_a_refusal_carries_nothing_of_an_error_that_the_caller_handles() -> None:
    with pytest.raises(SealedWorldError) as caught:
        try:
            raise KeyError(LABELS["W2"])
        except KeyError:
            make(bodies={})
    assert_closed(caught.value, "SCENARIO_COMMITMENT")


def test_two_worlds_with_one_seed_refuse() -> None:
    document = world_document("W1")
    document["seed"] = SEEDS["W0"]
    bodies = world_bodies()
    bodies["W1"] = canonical(document)
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


def test_two_worlds_with_the_same_bytes_refuse() -> None:
    bodies = world_bodies()
    bodies["W2"] = bodies["W1"]
    refuse_with("SCENARIO_COMMITMENT", bodies=bodies)


@pytest.mark.parametrize(
    "value",
    [
        datetime(2026, 11, 19),
        datetime(2026, 11, 19, 0, 0, 0),
        "2026-11-19",
        "2026-11-19T00:00:00",
        None,
        2026,
    ],
)
def test_date_that_is_no_plain_date_refuses(value: object) -> None:
    written = dict(WRITTEN)
    written["W0"] = value  # type: ignore[assignment]
    refuse_with("SCENARIO_COMMITMENT", written_on=written)


def test_reader_refuses_an_excluded_cell() -> None:
    document = world_document("W0")
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-b"
    bodies = world_bodies()
    bodies["W0"] = canonical(document)
    refuse_with("SCENARIO_EXCLUDED_CELL", bodies=bodies)


def test_reader_refuses_another_public_cache() -> None:
    refuse_with("SCENARIO_CACHE", public_cache_sha256="b" * 64)


def test_a_body_that_is_no_json_refuses_before_the_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reader(*_args: object, **_named: object) -> None:
        asked.append("reader")

    asked: list[str] = []
    monkeypatch.setattr(commit_scenarios, "admit_scenario", reader)
    bodies = world_bodies()
    bodies["W0"] = b"{"
    refuse_with("SCENARIO_SHAPE", bodies=bodies)
    assert asked == []


def test_a_world_that_is_no_finite_number_refuses_with_a_closed_code() -> None:
    bodies = world_bodies()
    assert bodies["W0"].count(b'"world":"W0"') == 1
    bodies["W0"] = bodies["W0"].replace(b'"world":"W0"', b'"world":1e400')
    refuse_with("SCENARIO_SHAPE", bodies=bodies)


@pytest.mark.parametrize("world", WORLDS)
def test_reader_refuses_a_cell_outside_the_frame(world: str) -> None:
    document = world_document(world)
    plants = document["plants"]
    assert isinstance(plants, list)
    plants[0]["cell"] = "syn-cell-z"
    bodies = world_bodies()
    bodies[world] = canonical(document)
    refuse_with("SCENARIO_SHAPE", bodies=bodies)


def test_wrong_schema_hash_is_the_reader_refusal() -> None:
    broken = FrozenSpecs(
        "a" * 40,
        (SpecFile(SCHEMA_PATH, "b" * 64, "c" * 40, ()),),
    )
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$") as caught:
        commitment_file(
            ROOT,
            broken,
            bodies=world_bodies(),
            written_on=dict(WRITTEN),
            frame_cells=FRAME_CELLS,
            excluded_cells=EXCLUDED_CELLS,
            public_cache_sha256=CACHE,
        )
    assert_closed(caught.value, "SPEC_CHANGED")


def test_function_prints_logs_and_writes_nothing(
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    seen: list[str] = []
    watching = False
    changing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def watch(event: str, args: tuple[object, ...]) -> None:
        if not watching:
            return
        if event == "open" and isinstance(args[2], int) and args[2] & changing:
            seen.append(event)
        if event in {"os.mkdir", "os.rename", "os.remove", "os.link", "os.symlink"}:
            seen.append(event)

    make()
    sys.addaudithook(watch)
    caplog.set_level(logging.DEBUG)
    watching = True
    make()
    calls = list(seen)
    (tmp_path / "control").write_text("x", encoding="ascii")
    watching = False
    captured = capsys.readouterr()
    assert (captured.out, captured.err, caplog.records) == ("", "", [])
    assert calls == []
    assert seen == ["open"]


def test_module_stays_small_and_reuses_named_helpers() -> None:
    text = MODULE.read_text(encoding="utf-8")
    assert len(text.splitlines()) < 125
    for name in (
        "canonical",
        "sha256",
        "json_object",
        "refuse",
        "scan_egress",
        "WORLDS",
    ):
        assert name in text
    for banned in (
        "print(",
        "logging",
        "decrypt",
        "COMMITMENT_PATH",
        "evals/sealed",
        "open(",
        "write_bytes",
        "write_text",
        "Path.read",
    ):
        assert banned not in text
    assert "admit_scenario" in text


@settings(deadline=None)
@given(st.permutations(("W0", "W1", "W2")), st.permutations(("W0", "W1", "W2")))
def test_any_mapping_order_gives_the_same_bytes(
    order: tuple[str, ...], days: tuple[str, ...]
) -> None:
    bodies = world_bodies()
    made = make(
        bodies={world: bodies[world] for world in order},
        written_on={world: WRITTEN[world] for world in days},
    )
    assert made == expected_bytes(bodies, WRITTEN)
