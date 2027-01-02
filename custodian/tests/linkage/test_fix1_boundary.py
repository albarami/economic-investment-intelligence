"""Output, error, raising-site and token plants."""

import csv
import dataclasses
import json
from pathlib import Path

import pytest
from fix1_support import (
    HEX,
    JOB_HEADER,
    RESIDENT_HEADER,
    WORKER_NATIONALITIES,
    _job,
    _quiet,
    _refuse,
    _set_hash,
)
from linkage_fixtures import (
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    L_TWO,
    P_STAYER,
    REG_A,
    link_work,
    one_establishment_world,
    register_rows,
    residence,
    salary_file,
    salary_record,
    spell,
    write_feeds,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.assemble import assemble
from eii_custodian.linkage.bundles import Loaded, load_bundles
from eii_custodian.linkage.spells import covers_month


def test_staging_name_present_is_refused_and_unchanged(tmp_path: Path) -> None:
    """A staging name already in the folder refuses before any input is read."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    output = tmp_path / "out"
    output.mkdir()
    staging = output / ".linked_job_month.csv.staging"
    staging.write_text("kept-staging\n", encoding="utf-8")
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "OUTPUT_NOT_EMPTY"
    assert staging.read_text(encoding="utf-8") == "kept-staging\n"


def test_dangling_symlink_in_the_output_folder_is_refused(tmp_path: Path) -> None:
    """A dangling symbolic link makes the output folder non-empty."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    output = tmp_path / "out"
    output.mkdir()
    link_path = output / "dangling"
    link_path.symlink_to(output / "missing-target")
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "OUTPUT_NOT_EMPTY"
    assert link_path.is_symlink()


def test_final_name_planted_during_publication_is_not_overwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A final name that appears before publication is left untouched."""
    from eii_custodian.linkage.publish import place_staged

    bundles, structure = one_establishment_world(tmp_path / "in")
    output = tmp_path / "out"
    real = place_staged

    def plant(source: Path, destination: Path) -> None:
        if destination.name == "linked_job_month.csv":
            destination.write_text("other-writer\n", encoding="utf-8")
        real(source, destination)

    monkeypatch.setattr("eii_custodian.linkage.publish.place_staged", plant)
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "OUTPUT_NOT_EMPTY"
    assert (output / "linked_job_month.csv").read_text(
        encoding="utf-8"
    ) == "other-writer\n"
    _no_output_except_foreign(output)


def _no_output_except_foreign(path: Path) -> None:
    names = {item.name for item in path.iterdir()}
    assert "linked_resident_month.csv" not in names
    assert "linkage_report.json" not in names
    assert not any(name.endswith(".staging") for name in names)


def test_malformed_manifest_leaks_neither_path_nor_marker(tmp_path: Path) -> None:
    """Broken manifest JSON is MISSING_MANIFEST, with no path and no output."""
    root = tmp_path / "SYN-MANIFEST-MARKER"
    bundles, structure = one_establishment_world(root)
    (bundles["employment.v1"] / "feed_manifest.json").write_text("{", encoding="utf-8")
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "MISSING_MANIFEST"
    _quiet(error, "SYN-MANIFEST-MARKER")


def test_malformed_table_leaks_neither_path_nor_marker(tmp_path: Path) -> None:
    """A table that is not text is ROW_SHAPE, with no path and no output."""
    root = tmp_path / "SYN-TABLE-MARKER"
    bundles, structure = one_establishment_world(root)
    path = bundles["wages.v1"] / "salary_record.csv"
    path.write_bytes(b"\xff\xfe")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "ROW_SHAPE"
    _quiet(error, "SYN-TABLE-MARKER")


def test_missing_column_is_schema_rejected_without_the_path(tmp_path: Path) -> None:
    """A required column absent from the header is SCHEMA_REJECTED."""
    root = tmp_path / "SYN-COLUMN-MARKER"
    bundles, structure = one_establishment_world(root)
    path = bundles["employment.v1"] / "employment_spell.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    index = rows[0].index("person_id")
    for row in rows:
        del row[index]
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    _set_hash(bundles["employment.v1"], "employment_spell.csv")
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "SCHEMA_REJECTED"
    _quiet(error, "SYN-COLUMN-MARKER")


def test_read_failure_is_io_failure_without_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError while reading a bundle is IO_FAILURE and names no path."""
    root = tmp_path / "SYN-READ-MARKER"
    bundles, structure = one_establishment_world(root)
    real = Path.open

    def fail(self: Path, *args: object, **kwargs: object) -> object:
        if self.suffix == ".csv":
            raise OSError(13, "denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail)
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "IO_FAILURE"
    _quiet(error, "SYN-READ-MARKER")


def test_write_failure_is_io_failure_without_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError while writing is IO_FAILURE, and this call's files are removed."""
    root = tmp_path / "SYN-WRITE-MARKER"
    bundles, structure = one_establishment_world(root)

    def fail(made: object, header: tuple[str, ...], rows: object) -> None:
        raise OSError(13, "denied", str(made.path / "SYN-WRITE-MARKER"))

    monkeypatch.setattr("eii_custodian.linkage.publish._write_csv", fail)
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "IO_FAILURE"
    _quiet(error, "SYN-WRITE-MARKER")


def test_manifest_of_the_wrong_shape_is_missing_manifest(tmp_path: Path) -> None:
    """A manifest that parses as a list is MISSING_MANIFEST."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    (bundles["employment.v1"] / "feed_manifest.json").write_text("[]", encoding="utf-8")
    assert _refuse(tmp_path, bundles, structure).reason == "MISSING_MANIFEST"


def test_tables_that_are_not_a_list_are_missing_table(tmp_path: Path) -> None:
    """A manifest whose tables value is not a list is MISSING_TABLE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["employment.v1"] / "feed_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["tables"] = "not-a-list"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _refuse(tmp_path, bundles, structure).reason == "MISSING_TABLE"


def test_table_member_that_is_not_an_object_is_missing_table(tmp_path: Path) -> None:
    """A tables entry that is not an object is MISSING_TABLE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["employment.v1"] / "feed_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["tables"] = ["not-an-object"]
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _refuse(tmp_path, bundles, structure).reason == "MISSING_TABLE"


def test_absent_table_listing_is_missing_table(tmp_path: Path) -> None:
    """A manifest that lists no table is MISSING_TABLE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["employment.v1"] / "feed_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["tables"] = []
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _refuse(tmp_path, bundles, structure).reason == "MISSING_TABLE"


def test_symlink_table_outside_the_bundle_is_refused(tmp_path: Path) -> None:
    """A table symlink that resolves outside the bundle is PATH_OUTSIDE_BUNDLE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    outside = tmp_path / "outside.csv"
    outside.write_text("secret\n", encoding="utf-8")
    table = bundles["employment.v1"] / "employment_spell.csv"
    table.unlink()
    table.symlink_to(outside)
    assert _refuse(tmp_path, bundles, structure).reason == "PATH_OUTSIDE_BUNDLE"


def test_manifest_symlink_outside_the_bundle_is_refused(tmp_path: Path) -> None:
    """A manifest symlink outside the bundle is refused before its bytes are read."""
    bundles, structure = one_establishment_world(tmp_path / "SYN-MANIFEST-LINK")
    outside = tmp_path / "SYN-MANIFEST-LINK-outside.json"
    outside.write_text('{"contract":"not-read"}', encoding="utf-8")
    manifest = bundles["residence.v1"] / "feed_manifest.json"
    manifest.unlink()
    manifest.symlink_to(outside)
    error = _refuse(tmp_path, bundles, structure)
    assert error.reason == "PATH_OUTSIDE_BUNDLE"
    rendered = str(error) + repr(error)
    assert "SYN-MANIFEST-LINK" not in rendered
    assert error.__cause__ is None
    assert error.__context__ is None


def test_month_of_the_wrong_shape_is_period_shape() -> None:
    """A month that is not YYYY-MM reaches the shape check."""
    with pytest.raises(LinkageRefusal) as caught:
        covers_month("2026-01-15", None, "2026/01")
    assert caught.value.reason == "PERIOD_SHAPE"


def test_conflicting_entity_declarations_are_unshown(tmp_path: Path) -> None:
    """Two declarations of one entity with different members are UNSHOWN_LEGAL_ENTITY."""
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    structure = (
        RegisterMonth(
            "2026-01",
            frozenset({E_A, E_B, E_C}),
            (
                (L_TWO, frozenset({E_B, E_C})),
                (L_TWO, frozenset({E_B})),
            ),
        ),
    )
    assert _refuse(tmp_path, bundles, structure).reason == "UNSHOWN_LEGAL_ENTITY"


def test_invalid_month_on_a_guard_row_is_schema_rejected() -> None:
    """A linked row that fails only its schema reaches SCHEMA_REJECTED."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(month="2026-13")],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "SCHEMA_REJECTED"


def test_legal_entity_absent_inside_assemble_is_reached() -> None:
    """assemble refuses a spell whose establishment entity is not in the register rows."""
    loaded = Loaded(
        legal_entity=(
            {
                "as_of_date": "2026-01-31",
                "legal_entity_id": "le-token",
                "group_id": "",
            },
        ),
        establishment=(
            {
                "as_of_date": "2026-01-31",
                "establishment_id": "es-token",
                "legal_entity_id": "missing-token",
                "registered_cell": "42",
            },
        ),
        employment_spell=(
            {
                "person_id": "p-token",
                "establishment_id": "es-token",
                "reference_month": "2026-01",
                "spell_start": "2026-01-01",
                "occupation_code": "1111",
                "nationality_group": "invented_group_alpha",
            },
        ),
        salary_file=(),
        salary_record=(),
        residence=(),
        seen_identifiers=frozenset(),
        registration_numbers=frozenset(),
        rejected_identifiers=0,
    )
    with pytest.raises(LinkageRefusal) as caught:
        assemble(loaded)
    assert caught.value.reason == "LEGAL_ENTITY_ABSENT"


def _strings(value: object, found: list[str]) -> None:
    if isinstance(value, str):
        found.append(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            _strings(key, found)
            _strings(item, found)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            _strings(item, found)
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for item in dataclasses.fields(value):
            _strings(getattr(value, item.name), found)


def test_assembly_boundary_holds_tokens_and_no_raw_identifier(tmp_path: Path) -> None:
    """Join keys past intake are tokens, and raw identifiers stay in the guard sets."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    del structure
    loaded = load_bundles(bundles, INVENTED_LINK_KEY)
    built = assemble(loaded)
    markers = loaded.seen_identifiers | loaded.registration_numbers
    assert P_STAYER in markers
    assert REG_A in markers
    found: list[str] = []
    _strings(built, found)
    for text in found:
        for marker in markers:
            assert marker not in text
    for job in built.jobs:
        for token in (job.person, job.group_id, job.legal_entity, job.establishment):
            assert HEX.fullmatch(token)
    for row in built.residents:
        for token in (row.person, row.group_id, row.establishment):
            assert HEX.fullmatch(token)
