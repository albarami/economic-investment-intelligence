"""Four places where the suite gives the loader's answer (document 03, sections 7 and 8).

The accident table is asked of a Public release only when a verified accident
selection exists; the grain is the exact writing of the core catalogue; an empty
engine version is refused; a member written twice in the manifest is refused at
every depth. Each specimen is also put to main's own manifest rules.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from builders import write_release
from hypothesis import given, settings
from hypothesis import strategies as st
from release_builders import (
    CHAIN_SOURCE,
    loader_reason,
    loader_text_reason,
    manifest_schema_errors,
    release_pairs,
    restate_manifest,
    table_item,
)

from eii_custodian.conformance.constants import RELEASE_CATALOGUE
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import _manifest
from eii_custodian.conformance.release_bind import (
    _table_items,
    take_declared_schemas,
)
from eii_custodian.conformance.release_checks import required_tables
from eii_custodian.conformance.release_tables import REGISTRY
from eii_custodian.conformance.tally import Tally

ACCIDENT = "pub_accident_zone"
MISSING = ("DAT-70", "MISSING_TABLE")
INVALID = ("DAT-70", "MANIFEST_INVALID")
GRAIN = ("DAT-71", "GRAIN")
ENGINE = ("DAT-80", "ENGINE_VERSIONS")
CLOSED = ("DAT-127", "CLOSED_VALUE")
# The writer's words, from the core catalogue, and those of document 03.
WRITTEN = "source zone x source year"
DOCUMENT = "source zone \u00d7 source year"
MAIN = {"duckdb": "2.0.0", "postgis_target": "3", "python": "3.11"}
ENTRY = {"name": "fc_register", "sha256": "ab" * 32}
ROW = {
    "source_zone": "zone-alpha",
    "period": "2024",
    "zone_code": "",
    "accident_count": "3",
    "coverage_key": "counted",
    "as_of": "2026-01-15",
    "source_id": CHAIN_SOURCE,
}


def _selection(named: bool) -> ReleaseDependencies:
    """The caller's word on whether a verified accident selection exists."""
    if not named:
        return ReleaseDependencies()
    return ReleaseDependencies(accident_selection_verified=True)


def _public(
    directory: Path, *, table: bool, rows: list[dict[str, str]] | None = None
) -> Path:
    """A passing Public specimen with or without the accident table."""
    return write_release(
        directory / "public",
        "public_only",
        {ACCIDENT: rows or []} if table else {},
        complete=True,
        omit=() if table else (ACCIDENT,),
    )


def _document(release: Path) -> dict[str, object]:
    loaded = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _names(release: Path) -> set[str]:
    tables = _document(release)["tables"]
    assert isinstance(tables, list)
    return {str(item["name"]) for item in tables}


# T1: the accident table and the selection.


@pytest.mark.parametrize("table", [False, True], ids=["absent", "present"])
def test_a_public_release_without_a_named_selection_passes_either_way(
    tmp_path: Path, table: bool
) -> None:
    release = _public(tmp_path, table=table)
    assert (ACCIDENT in _names(release)) is table
    assert release_pairs(release, _selection(False)) == set()
    assert release_pairs(release) == set()
    assert loader_reason(_document(release)) is None


def test_with_a_named_selection_the_absent_accident_table_is_missing(
    tmp_path: Path,
) -> None:
    release = _public(tmp_path, table=False)
    assert ACCIDENT not in _names(release)
    assert release_pairs(release, _selection(True)) == {MISSING}
    # The loader never learns of a selection: the producer is the other side.
    assert loader_reason(_document(release)) is None


def test_with_a_named_selection_the_present_accident_table_passes(
    tmp_path: Path,
) -> None:
    release = _public(tmp_path, table=True, rows=[dict(ROW)])
    assert ACCIDENT in _names(release)
    assert release_pairs(release, _selection(True)) == set()
    assert loader_reason(_document(release)) is None


@pytest.mark.parametrize("named", [False, True], ids=["no selection", "selection"])
def test_a_wrong_value_in_an_accident_row_is_refused_in_both_states(
    tmp_path: Path, named: bool
) -> None:
    """One change, the coverage key; the table is permitted, its rows are checked."""
    good = _public(tmp_path / "good", table=True, rows=[dict(ROW)])
    assert release_pairs(good, _selection(named)) == set()
    wrong = _public(
        tmp_path / "wrong", table=True, rows=[{**ROW, "coverage_key": "not-a-key"}]
    )
    assert release_pairs(wrong, _selection(named)) == {CLOSED}


def test_the_selection_changes_only_what_a_public_release_must_hold() -> None:
    """The protected inventory is the same with and without a named selection."""
    protected = required_tables("protected", _selection(False))
    assert ACCIDENT in protected
    assert required_tables("protected", _selection(True)) == protected
    public = required_tables("public_only", _selection(False))
    assert required_tables("public_only", _selection(True)) == public | {ACCIDENT}
    assert ACCIDENT not in public


# T2: the grain.


def _with_grain(release: Path, grain: str) -> dict[str, object]:
    """Restate the accident entry's grain; the release identity is computed again."""
    tables = _document(release)["tables"]
    assert isinstance(tables, list)
    entry = next(item for item in tables if item["name"] == ACCIDENT)
    entry["grain"] = grain
    return restate_manifest(release, tables=tables)


def test_an_accident_entry_with_the_writers_grain_passes(tmp_path: Path) -> None:
    release = _public(tmp_path, table=True)
    document = _with_grain(release, WRITTEN)
    assert release_pairs(release) == set()
    assert loader_reason(document) is None


@pytest.mark.parametrize(
    "grain",
    [
        "not-the-grain",
        DOCUMENT,
        "Source zone x source year",
        "source zone X source year",
        "source zone  x source year",
        "source zone x source year ",
    ],
    ids=[
        "unrelated",
        "the document's spelling",
        "another case",
        "an upper-case sign",
        "two spaces",
        "a trailing space",
    ],
)
def test_an_accident_entry_with_another_grain_is_refused(
    tmp_path: Path, grain: str
) -> None:
    """One change, the grain; signs, spaces and case are not normalised."""
    release = _public(tmp_path, table=True)
    document = _with_grain(release, grain)
    assert release_pairs(release) == {GRAIN}
    # The loader asks only for a text here: the writer's words are the measure.
    assert loader_reason(document) is None


def _grain_pairs(name: str, grain: str) -> set[tuple[str, str]]:
    """What the manifest bind refuses in one otherwise sound entry with this grain."""
    item = table_item(name, f"tables/{name}.parquet", "00" * 32, 0)
    item["grain"] = grain
    tally = Tally()
    _table_items([item], tally)
    take_declared_schemas()
    return {(entry.rule_id, entry.reason) for entry in tally.entries()}


def test_every_table_is_measured_by_the_grain_the_writer_takes_from_core() -> None:
    """Both sides computed: the writer's `by_name(name).grain`, the suite's refusal."""
    from eii_core.manifest import CATALOGUE, by_name

    written = {table.name: table.grain for table in CATALOGUE}
    assert set(written) == set(RELEASE_CATALOGUE)
    differing = 0
    for name in sorted(written):
        catalogue = by_name(name)
        assert catalogue is not None
        assert _grain_pairs(name, catalogue.grain) == set(), name
        assert _grain_pairs(name, catalogue.grain + " ") == {GRAIN}, name
        if REGISTRY[name].grain != catalogue.grain:
            differing += 1
            assert _grain_pairs(name, REGISTRY[name].grain) == {GRAIN}, name
    assert differing > 0
    assert REGISTRY[ACCIDENT].grain == DOCUMENT
    assert written[ACCIDENT] == WRITTEN


def test_a_table_the_core_catalogue_does_not_name_keeps_the_registrys_grain() -> None:
    from eii_core.manifest import by_name

    unnamed = sorted(name for name in REGISTRY if by_name(name) is None)
    assert unnamed == ["release_manifest"]
    for name in unnamed:
        assert _grain_pairs(name, REGISTRY[name].grain) == set(), name
        assert _grain_pairs(name, "not-the-grain") == {GRAIN}, name


# T3: an empty engine version.


@pytest.mark.parametrize("key", ["duckdb", "postgis_target", "python"])
def test_an_empty_version_of_one_engine_is_refused(tmp_path: Path, key: str) -> None:
    """One change, one empty text, with the release identity computed again."""
    from eii_core.manifest import engine_versions_reason

    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    engines = {**MAIN, key: ""}
    document = restate_manifest(release, engine_versions=engines)
    assert release_pairs(release) == {ENGINE}
    assert manifest_schema_errors(document) == ()
    assert engine_versions_reason(engines) == "manifest_type_invalid"
    assert loader_reason(document) == "manifest_type_invalid"


# T4: a member written twice.


def _text(value: object, path: tuple[object, ...], pair: str, last: bool) -> str:
    """JSON text of `value` with the member text `pair` added in the object at `path`."""
    if not path:
        assert isinstance(value, dict)
        members = [f"{json.dumps(k)}:{json.dumps(v)}" for k, v in value.items()]
        return "{" + ",".join([*members, pair] if last else [pair, *members]) + "}"
    head, rest = path[0], path[1:]
    if isinstance(value, dict):
        return (
            "{"
            + ",".join(
                json.dumps(k)
                + ":"
                + (_text(v, rest, pair, last) if k == head else json.dumps(v))
                for k, v in value.items()
            )
            + "}"
        )
    assert isinstance(value, list)
    return (
        "["
        + ",".join(
            _text(v, rest, pair, last) if index == head else json.dumps(v)
            for index, v in enumerate(value)
        )
        + "]"
    )


def _at(value: object, path: tuple[object, ...]) -> dict[str, object]:
    for step in path:
        value = value[step]  # type: ignore[index]
    assert isinstance(value, dict)
    return value


def _doubled(
    document: dict[str, object],
    path: tuple[object, ...],
    member: str,
    other: object = None,
    *,
    equal: bool,
    last: bool = False,
) -> str:
    """Manifest text in which `member` of the object at `path` stands twice.

    The added pair comes first unless `last`, so a reader that keeps the last
    of two members decodes the unchanged manifest.
    """
    value = _at(document, path)[member] if equal else other
    return _text(document, path, f"{json.dumps(member)}:{json.dumps(value)}", last)


PLACES: dict[str, tuple[tuple[object, ...], str]] = {
    "top": ((), "build_id"),
    "table entry": (("tables", 0), "grain"),
    "listed input": (("listed_inputs", 0), "sha256"),
    "engine versions": (("engine_versions",), "postgis_target"),
}


def _listing(directory: Path) -> Path:
    """A passing Public specimen that also lists one input."""
    release = write_release(directory, "public_only", {}, complete=True)
    restate_manifest(release, listed_inputs=[dict(ENTRY)])
    return release


@pytest.mark.parametrize("place", sorted(PLACES))
@pytest.mark.parametrize("equal", [True, False], ids=["equal", "different"])
def test_a_member_written_twice_in_the_manifest_is_refused(
    tmp_path: Path, place: str, equal: bool
) -> None:
    """One change to the raw text: one member stands twice."""
    release = _listing(tmp_path / "release")
    document = _document(release)
    path, member = PLACES[place]
    single = json.dumps(document, separators=(",", ":"))
    (release / "manifest.json").write_text(single, encoding="utf-8")
    assert release_pairs(release) == set()
    assert loader_text_reason(single) is None
    text = _doubled(document, path, member, "other", equal=equal)
    assert text != single
    assert json.loads(text) == document
    (release / "manifest.json").write_text(text, encoding="utf-8")
    assert release_pairs(release) == {INVALID}
    assert loader_text_reason(text) == "duplicate_key"


def _object_paths(
    value: object, path: tuple[object, ...] = ()
) -> Iterator[tuple[object, ...]]:
    """The path of every non-empty object of a decoded document."""
    if isinstance(value, dict):
        if value:
            yield path
        for key, item in value.items():
            yield from _object_paths(item, (*path, key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _object_paths(item, (*path, index))


@pytest.fixture(scope="module")
def listing(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    release = _listing(tmp_path_factory.mktemp("doubled") / "release")
    return release, (release / "manifest.json").read_text(encoding="utf-8")


@settings(deadline=None, max_examples=60)
@given(data=st.data())
def test_any_member_written_twice_at_any_depth_is_refused(
    listing: tuple[Path, str], data: st.DataObject
) -> None:
    release, original = listing
    document = json.loads(original)
    paths = list(_object_paths(document))
    assert {(), ("engine_versions",), ("listed_inputs", 0), ("tables", 0)} <= set(paths)
    path = data.draw(st.sampled_from(paths))
    member = data.draw(st.sampled_from(sorted(_at(document, path))))
    equal = data.draw(st.booleans())
    other = data.draw(st.one_of(st.none(), st.booleans(), st.integers(), st.text()))
    last = data.draw(st.booleans())
    text = _doubled(document, path, member, other, equal=equal, last=last)
    target = release / "manifest.json"
    try:
        target.write_text(text, encoding="utf-8")
        tally = Tally()
        assert _manifest(release, tally) is None
        found = {(entry.rule_id, entry.reason) for entry in tally.entries()}
    finally:
        target.write_text(original, encoding="utf-8")
    assert found == {INVALID}
    assert loader_text_reason(text) == "duplicate_key"
