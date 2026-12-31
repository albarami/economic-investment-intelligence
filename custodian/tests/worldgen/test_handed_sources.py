"""Byte bounds of the sources handed over to the world build.

Every copy, size and bound here is invented and small. The committed file and
the registry may be read.
"""

from __future__ import annotations

import json
import traceback
from dataclasses import MISSING, FrozenInstanceError, fields, replace
from datetime import date
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen import test_start_conditions as starts
from custodian.tests.worldgen.test_sealed_world_entry import request
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen import build
from eii_custodian.worldgen import start_conditions as start
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.handed_sources import read_handed_sources

ROOT = repository_root(Path(__file__))
COMMITTED = ROOT / "custodian/worldgen/handed_sources.yaml"
REGISTRY = ROOT / "custodian/publicdata/sources.yaml"
HANDED = (
    "fc_register",
    "events_visit_qatar",
    "weather_openmeteo/2024-2025/point",
)
FILLS = {
    "fc_register": "world_input",
    "events_visit_qatar": "pub_dated_event",
    "weather_openmeteo/2024-2025/point": "world_input",
}
DAY = "2031-05-06"
EVIDENCE = "invented confirmation of an invented bound"
BOUND = 4096
PLANTED_FOLDER = "syn-planted-folder"
WORLD_INPUT = "world_input"


def _row(
    *,
    bound: object = BOUND,
    day: object = DAY,
    evidence: object = EVIDENCE,
    fills: object = WORLD_INPUT,
) -> str:
    def cell(value: object) -> str:
        if value is None:
            return "null"
        if value is True:
            return "true"
        if value is False:
            return "false"
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        return json.dumps(value)

    return (
        f"  byte_bound: {cell(bound)}\n"
        f"  confirmed_on: {cell(day)}\n"
        f"  evidence: {cell(evidence)}\n"
        f"  fills: {cell(fills)}\n"
    )


def _document(
    rows: dict[str, str] | None = None,
    *,
    bound: object = BOUND,
) -> bytes:
    if rows is None:
        rows = {key: _row(bound=bound, fills=FILLS[key]) for key in HANDED}
    return "".join(f"{json.dumps(key)}:\n{body}" for key, body in rows.items()).encode()


def _write(path: Path, body: bytes) -> Path:
    path.write_bytes(body)
    return path


def _confirmed(
    folder: Path, *, bound: int = BOUND, bounds: dict[str, int] | None = None
) -> Path:
    rows = {
        key: _row(
            bound=bound if bounds is None else bounds[key],
            fills=FILLS[key],
        )
        for key in HANDED
    }
    return _write(folder / "handed_sources.yaml", _document(rows))


def _world(folder: Path, *, bounds: Path | None = None) -> start.StartInputs:
    copies = tuple(starts._copy(folder / "cache", key) for key in HANDED)
    inputs = starts._world(folder, copies=copies)
    return replace(
        inputs,
        required_sources=frozenset(HANDED),
        handed_sources=bounds if bounds is not None else _confirmed(folder),
    )


def _refusal(body: bytes) -> WorldRefusal:
    with pytest.raises(WorldRefusal) as caught:
        read_handed_sources(body)
    return caught.value


def _shown(error: BaseException) -> str:
    parts = ["".join(traceback.format_exception(error)), str(error), repr(error)]
    parts += [repr(error.args), repr(vars(error))]
    cause = error.__cause__
    context = error.__context__
    for link in (cause, context):
        if link is not None:
            parts += [str(link), repr(link), repr(getattr(link, "args", ()))]
    return "\n".join(parts)


def _tables_of(key: str) -> frozenset[str]:
    names: set[str] = set()
    for entry in load_registry(REGISTRY):
        if entry.key == key or entry.key.startswith(key + "/"):
            names.update(entry.release_tables)
    return frozenset(names)


def test_the_reader_returns_an_immutable_row_for_each_handed_key() -> None:
    held = read_handed_sources(_document())
    assert frozenset(held.rows) == frozenset(HANDED)
    row = held.rows["fc_register"]
    assert row.byte_bound == BOUND
    assert row.confirmed_on == date.fromisoformat(DAY)
    assert row.evidence == EVIDENCE
    assert row.fills == WORLD_INPUT
    with pytest.raises((FrozenInstanceError, TypeError, AttributeError)):
        held.rows["fc_register"] = row  # type: ignore[index]


def test_a_null_bound_is_a_valid_unconfirmed_row() -> None:
    held = read_handed_sources(COMMITTED.read_bytes())
    for key in HANDED:
        row = held.rows[key]
        assert row.byte_bound is None
        assert row.confirmed_on is None
        assert row.evidence is None
        assert row.fills == FILLS[key]


def test_the_committed_file_names_each_handed_key_and_no_other() -> None:
    held = read_handed_sources(COMMITTED.read_bytes())
    assert frozenset(held.rows) == build.HANDED_OVER
    assert frozenset(held.rows) == frozenset(HANDED)


def test_each_fills_name_is_one_the_registry_allows() -> None:
    held = read_handed_sources(COMMITTED.read_bytes())
    for key, row in held.rows.items():
        tables = _tables_of(key)
        if row.fills == WORLD_INPUT:
            own = next(
                entry.release_tables
                for entry in load_registry(REGISTRY)
                if entry.key == key
            )
            assert own == ()
        else:
            assert row.fills in tables


def test_the_committed_file_beside_whole_copies_makes_all_three_missing(
    tmp_path: Path,
) -> None:
    inputs = _world(tmp_path, bounds=COMMITTED)
    assert start.missing_conditions(inputs) == HANDED
    error = starts._refusal(inputs)
    assert error.args == ("start_source",)


def test_confirmed_bounds_and_whole_copies_let_the_start_pass(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


def test_a_body_one_byte_over_its_bound_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    bounds = {copy.key: starts._body(copy).stat().st_size for copy in inputs.sources}
    bounds[HANDED[0]] -= 1
    inputs = replace(inputs, handed_sources=_confirmed(tmp_path, bounds=bounds))
    assert start.missing_conditions(inputs) == (HANDED[0],)
    assert starts._refusal(inputs).args == ("start_source",)


def test_a_body_of_exactly_the_bound_passes(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    rows = {
        copy.key: _row(
            bound=starts._body(copy).stat().st_size,
            fills=FILLS[copy.key],
        )
        for copy in inputs.sources
    }
    path = _write(tmp_path / "exact.yaml", _document(rows))
    inputs = replace(inputs, handed_sources=path)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


def test_a_body_over_its_bound_is_never_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inputs = _world(tmp_path)
    body = starts._body(inputs.sources[0])
    bounds = {copy.key: starts._body(copy).stat().st_size for copy in inputs.sources}
    bounds[HANDED[0]] -= 1
    inputs = replace(inputs, handed_sources=_confirmed(tmp_path, bounds=bounds))
    opened: list[Path] = []
    hashed: list[Path] = []
    original_open = Path.open
    original_read = start.read_snapshot

    def watch_open(self: Path, *args: object, **kwargs: object):
        opened.append(self)
        return original_open(self, *args, **kwargs)

    def watch_read(directory: Path, identity: str):
        hashed.append(directory)
        return original_read(directory, identity)

    monkeypatch.setattr(Path, "open", watch_open)
    monkeypatch.setattr(start, "read_snapshot", watch_read)
    assert start.missing_conditions(inputs) == (HANDED[0],)
    assert body not in opened
    assert inputs.sources[0].folder not in hashed


def test_a_body_that_is_no_regular_file_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    body = starts._body(inputs.sources[0])
    body.unlink()
    body.mkdir()
    assert start.missing_conditions(inputs) == (HANDED[0],)


def test_a_body_that_is_a_link_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    body = starts._body(inputs.sources[0])
    kept = body.with_name("kept-body")
    body.rename(kept)
    body.symlink_to(kept)
    assert body.read_bytes() == kept.read_bytes()
    assert start.missing_conditions(inputs) == (HANDED[0],)


def test_a_required_source_beyond_the_three_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    extra = starts._copy(tmp_path / "extra", "invented-source")
    inputs = replace(
        inputs,
        sources=(*inputs.sources, extra),
        required_sources=inputs.required_sources | {extra.key},
    )
    assert extra.key in start.missing_conditions(inputs)
    assert starts._refusal(inputs).args == ("start_source",)


def test_a_broken_file_makes_every_handed_source_missing(tmp_path: Path) -> None:
    broken = _write(tmp_path / "broken.yaml", b"[: not yaml")
    inputs = _world(tmp_path, bounds=broken)
    assert start.missing_conditions(inputs) == HANDED
    assert starts._refusal(inputs).args == ("start_source",)


def test_true_is_not_a_bound() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=True, fills=WORLD_INPUT)
    error = _refusal(_document(rows))
    assert error.args == ("handed_sources",)


def test_a_bound_without_evidence_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_bound_without_a_day_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_without_a_bound_is_refused() -> None:
    rows = {
        key: _row(bound=None, day=None, evidence=None, fills=FILLS[key])
        for key in HANDED
    }
    rows["fc_register"] = _row(bound=None, day=DAY, evidence=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_evidence_without_a_bound_is_refused() -> None:
    rows = {
        key: _row(bound=None, day=None, evidence=None, fills=FILLS[key])
        for key in HANDED
    }
    rows["fc_register"] = _row(
        bound=None, day=None, evidence=EVIDENCE, fills=WORLD_INPUT
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_an_extra_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills=WORLD_INPUT) + "  extra: invented\n"
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_missing_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = (
        '  byte_bound: 4096\n  confirmed_on: "2031-05-06"\n  fills: world_input\n'
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_doubled_key_is_refused() -> None:
    body = _document() + b'"fc_register":\n' + _row(fills=WORLD_INPUT).encode()
    assert _refusal(body).args == ("handed_sources",)


def test_a_doubled_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills=WORLD_INPUT) + "  fills: world_input\n"
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_missing_row_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED if key != "fc_register"}
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_an_extra_key_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["invented-source"] = _row()
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_text_is_not_the_bytes_of_the_file() -> None:
    with pytest.raises(WorldRefusal) as caught:
        read_handed_sources(_document().decode())  # type: ignore[arg-type]
    assert caught.value.args == ("handed_sources",)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_document_that_is_no_mapping_is_refused() -> None:
    assert _refusal(b"- invented\n").args == ("handed_sources",)


def test_unreadable_yaml_is_refused() -> None:
    assert _refusal(b"[: not yaml").args == ("handed_sources",)


def test_a_day_that_is_no_scalar_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = (
        "  byte_bound: 4096\n"
        '  confirmed_on: ["2031-05-06"]\n'
        '  evidence: "invented confirmation of an invented bound"\n'
        "  fills: world_input\n"
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_handed_sources_value_that_is_no_path_is_refused(tmp_path: Path) -> None:
    inputs = request(tmp_path)
    other = replace(
        inputs,
        start=replace(inputs.start, handed_sources=str(inputs.start.handed_sources)),
    )
    with pytest.raises(WorldRefusal, match=r"^WORLD_INPUT$"):
        build.prepare_world(other)


def test_a_bound_that_is_not_above_zero_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=0, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_negative_bound_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=-1, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_that_is_no_date_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day="2031-13-40", fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


@pytest.mark.parametrize(
    "day", ["2031-05-06T07:08:09", "2031-W19-2", "2031" + "0506", " 2031-05-06"]
)
def test_a_day_in_another_form_is_refused(day: str) -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day=day)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_without_quotes_is_the_same_day() -> None:
    body = _document().replace(json.dumps(DAY).encode(), DAY.encode())
    assert DAY.encode() in body
    assert json.dumps(DAY).encode() not in body
    assert read_handed_sources(body) == read_handed_sources(_document())


def test_blank_evidence_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence="   ", fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_blank_fills_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills="  ")
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_reader_refusal_holds_no_row_path_or_size() -> None:
    planted = "syn-secret-row-text"
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence=planted, bound=True, fills=WORLD_INPUT)
    error = _refusal(_document(rows))
    shown = _shown(error)
    assert planted not in shown
    assert "4096" not in shown
    assert error.__cause__ is None
    assert error.__context__ is None


@pytest.mark.parametrize(
    ("whole", "broken"),
    [(str(BOUND), "0x1f"), (str(BOUND), "1:30"), (json.dumps(DAY), '"2031-99-99"')],
)
def test_a_refused_value_leaves_no_earlier_error(whole: str, broken: str) -> None:
    body = _document().replace(whole.encode(), broken.encode(), 1)
    error = _refusal(body)
    assert error.args == ("handed_sources",)
    assert error.__context__ is None
    assert error.__cause__ is None


def test_a_start_refusal_holds_no_size_or_path(tmp_path: Path) -> None:
    folder = tmp_path / PLANTED_FOLDER
    inputs = _world(folder, bounds=COMMITTED)
    error = starts._refusal(inputs)
    shown = starts._shown(error)
    body = starts._body(inputs.sources[0])
    for planted in (
        PLANTED_FOLDER,
        str(tmp_path),
        str(COMMITTED),
        str(body),
        str(body.stat().st_size),
    ):
        assert planted not in shown
    assert error.__cause__ is None
    assert error.__context__ is None


def test_two_bounds_change_the_identity_of_the_start_files(tmp_path: Path) -> None:
    first = request(tmp_path / "one")
    second = request(tmp_path / "two")
    changed = tmp_path / "two" / "handed_sources.yaml"
    changed.write_bytes(
        second.start.handed_sources.read_bytes().replace(b"4096", b"4097")
    )
    second = replace(second, start=replace(second.start, handed_sources=changed))
    names = dict(build._start_files(first))
    other = dict(build._start_files(second))
    assert "start/handed_sources" in names
    assert names["start/handed_sources"] != other["start/handed_sources"]
    assert build.prepare_world(first).identity != build.prepare_world(second).identity


def test_handed_sources_is_a_required_field_without_a_default(tmp_path: Path) -> None:
    declared = {field.name: field for field in fields(start.StartInputs)}
    assert "handed_sources" in declared
    assert declared["handed_sources"].default is MISSING
    assert declared["handed_sources"].default_factory is MISSING
    inputs = _world(tmp_path)
    arguments = {name: getattr(inputs, name) for name in declared}
    del arguments["handed_sources"]
    with pytest.raises(TypeError, match="handed_sources"):
        start.StartInputs(**arguments)


def test_no_field_says_that_the_guard_is_off() -> None:
    names = {field.name for field in fields(start.StartInputs)}
    assert "handed_sources" in names
    assert not any("off" in name or "skip" in name or "guard" in name for name in names)


@settings(deadline=None)
@given(blob=st.binary(max_size=200))
def test_random_bytes_never_raise_outside_the_closed_refusal(blob: bytes) -> None:
    try:
        read_handed_sources(blob)
    except WorldRefusal as error:
        assert error.args == ("handed_sources",)
        assert error.__cause__ is None
        assert error.__context__ is None
