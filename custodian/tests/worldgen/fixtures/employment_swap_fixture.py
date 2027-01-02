"""Invented contract-shaped employment spells; the row ceiling is fixture-only.

ASSUMPTION (OI-n2): the raw rows use the employment.v1 contract fields, and the
ceiling below is this fixture's own declaration, never a production volume.
The baseline is an independently authored specimen. The monthly producer
is exercised separately in the contract tests.
"""

import csv
import json
from dataclasses import replace
from pathlib import Path

from builders import write_catalogue, write_register
from linkage_fixtures import (
    CELL_A,
    E_A,
    INVENTED_LINK_KEY,
    P_LEAVER,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    residence,
    salary_file,
    salary_record,
)

from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.worldgen.adapters.employment_swap import (
    EmploymentSwapRequest,
    EmploymentSwapResult,
)
from eii_custodian.worldgen.adapters.residence_swap import (
    OriginMarker,
    SwapLineage,
    compare_generated_and_swap,
)

# The fixture's own declared envelope: the most rows any specimen here supplies.
FIXTURE_ROW_CEILING = 4
MARKERS = CONTRACT_MARKERS["employment.v1"]
SEED = "invented-employment-swap-seed"
PRODUCED_AT = "2026-02-01T00:00:00Z"
MONTH = "2026-01"
NEXT_MONTH = "2026-02"
INVENTED_ACTIVITY = "A"
SPELL_KEYS = (
    "reference_month",
    "person_id",
    "establishment_id",
    "spell_start",
    "spell_end",
)
JOB_KEYS = (
    "month",
    "person_token",
    "group_token",
    "establishment_token",
    "wage_status",
)
RESIDENT_KEYS = ("month", "person_token", "establishment_token")
RawRow = dict[str, str | None]

# The DAT-02 spelling classes: the unchanged stages read each of these as the
# same identifier (identifiers.py's translation, boundary trim and case fold).
ALIAS_WAYS = (
    "case",
    "spaces",
    "nonbreaking",
    "trim",
    "trim_unicode",
    "arabic_indic",
    "extended_indic",
)
ARABIC_INDIC_DIGITS = {ord(digit): 0x0660 + int(digit) for digit in "0123456789"}
EXTENDED_INDIC_DIGITS = {ord(digit): 0x06F0 + int(digit) for digit in "0123456789"}


def identifier_alias(identifier: str, way: str) -> str:
    """One DAT-02 spelling of the same identifier, still valid and distinct."""
    if way == "case":
        return identifier.lower()
    if way == "spaces":
        return " " + identifier.replace("-", " - ") + " "
    if way == "nonbreaking":
        return "\u00a0" + identifier.replace("-", "\u00a0-\u00a0") + "\u00a0"
    if way == "trim":
        return "\t" + identifier + "\t"
    if way == "trim_unicode":
        return "\u2000" + identifier + "\u3000"
    if way == "arabic_indic":
        return identifier.translate(ARABIC_INDIC_DIGITS)
    return identifier.translate(EXTENDED_INDIC_DIGITS)


def swap_rows() -> tuple[RawRow, ...]:
    """Two invented spells: one open since an earlier month, one closed."""
    return (
        {
            **MARKERS,
            "reference_month": MONTH,
            "person_id": P_STAYER,
            "establishment_id": E_A,
            "spell_start": "2025-11-15",
            "spell_end": None,
            "occupation_text": "invented swap title one",
            "occupation_code": "1111",
            "employer_sector": "private",
            "worksite_basis": "registered_address",
            "gender": None,
            "nationality_group": "invented_group_alpha",
        },
        {
            **MARKERS,
            "reference_month": MONTH,
            "person_id": P_LEAVER,
            "establishment_id": E_A,
            "spell_start": "2026-01-01",
            "spell_end": "2026-01-20",
            "occupation_text": "invented swap title two",
            "occupation_code": "2222",
            "employer_sector": "private",
            "worksite_basis": "registered_address",
            "gender": None,
            "nationality_group": "invented_group_beta",
        },
    )


def baseline_rows() -> tuple[RawRow, ...]:
    """Authored apart from the swap rows: the same keys, other record values."""
    leaver: RawRow = {
        "nationality_group": "invented_group_beta",
        "gender": None,
        "worksite_basis": "registered_address",
        "employer_sector": "private",
        "occupation_code": "2222",
        "occupation_text": "invented baseline title for the closed spell",
        "spell_end": "2026-01-20",
        "spell_start": "2026-01-01",
        "establishment_id": E_A,
        "person_id": P_LEAVER,
        "reference_month": MONTH,
        **MARKERS,
    }
    stayer: RawRow = {
        "nationality_group": "invented_group_alpha",
        "gender": None,
        "worksite_basis": "registered_address",
        "employer_sector": "private",
        "occupation_code": "1111",
        "occupation_text": "invented baseline title for the open spell",
        "spell_end": None,
        "spell_start": "2025-11-15",
        "establishment_id": E_A,
        "person_id": P_STAYER,
        "reference_month": MONTH,
        **MARKERS,
    }
    return (leaver, stayer)


def coverage_document(period: str, months: tuple[str, ...]) -> dict[str, object]:
    """An invented coverage declaration; the adapter adds only the gender gap."""
    return {
        "contract": "employment.v1",
        "reference_period": period,
        "in_scope": "Invented stand-in coverage for the employment swap.",
        "exclusions": [
            {
                "code": "outside",
                "description": "Not in the stand-in.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "known_gaps": ["invented gap"],
        "months": [{"month": month, "status": "complete"} for month in months],
    }


def base_request(
    directory: Path, months: tuple[str, ...] = (MONTH,)
) -> EmploymentSwapRequest:
    """One invented establishment with wages and homes for both invented workers."""
    files = [
        salary_file(index, E_A, month, "5000.00", "2")
        for index, month in enumerate(months, start=1)
    ]
    records = []
    homes = []
    for index, month in enumerate(months, start=1):
        records.append(salary_record(index, "1", P_STAYER))
        records.append(
            salary_record(index, "2", P_LEAVER, net="2000.00", basic="1800.00")
        )
        homes.append(residence(month, P_STAYER, CELL_A))
        homes.append(residence(month, P_LEAVER, CELL_A))
    bundles, structure = one_establishment_world(
        directory / "companions",
        files=files,
        records=records,
        homes=homes,
        months=months,
    )
    support = directory / "support"
    support.mkdir(parents=True, exist_ok=True)
    catalogue = support / "cells.csv"
    write_catalogue(catalogue, ((CELL_A, "9", "true"),))
    register = support / "register.csv"
    centre = support / "centre.csv"
    write_register(register, ())
    write_register(centre, ())
    period = months[0] + "/" + months[-1]
    return EmploymentSwapRequest(
        raw_rows=swap_rows(),
        reference_period=period,
        coverage=coverage_document(period, months),
        row_ceiling=FIXTURE_ROW_CEILING,
        seed=SEED,
        marker=OriginMarker("synthetic", "employment_swap", "1"),
        lineage=SwapLineage(
            "Synthetic", "employment_swap", "1", "invented_employment_swap"
        ),
        output_dir=directory / "swap",
        link_output=directory / "link",
        produced_at=PRODUCED_AT,
        bundles=bundles,
        register_file=register,
        fc_register_file=centre,
        cell_catalogue=catalogue,
        dependencies=FeedDependencies(register_months=structure),
        link_key=INVENTED_LINK_KEY,
        nationality_groups=WORKER_NATIONALITIES,
        work_parent=link_work(directory / "link"),
    )


def drawn_request(directory: Path) -> EmploymentSwapRequest:
    """The drawn path: invented placeholder codes from the existing draw.

    The fixture, never the adapter, calls the existing ``prepare_gender`` and
    ``draw_gender`` on the invented calibration of ``invented_gender``.
    """
    from custodian.tests.worldgen.test_employment_gender import invented_gender

    from eii_custodian.worldgen.employment.gender import draw_gender, prepare_gender
    from eii_custodian.worldgen.employment.streams import stream

    request = base_request(directory)
    state, declaration = invented_gender(directory / "gender")
    prepared = prepare_gender(state, declaration)
    generator = stream(SEED, "gender")
    rows = tuple(
        {
            **row,
            "gender": draw_gender(
                prepared, str(row["occupation_code"])[0], INVENTED_ACTIVITY, generator
            ),
        }
        for row in request.raw_rows
    )
    return replace(
        request,
        raw_rows=rows,
        dependencies=replace(
            request.dependencies,
            gender_status="drawn",
            gender_declaration=declaration,
        ),
    )


def baseline(request: EmploymentSwapRequest) -> EmploymentSwapRequest:
    """The independently authored specimen, carrying the request's gender cells."""
    supplied = {
        (row["person_id"], row["spell_start"]): row["gender"]
        for row in request.raw_rows
    }
    rows = tuple(
        {**row, "gender": supplied[(row["person_id"], row["spell_start"])]}
        for row in baseline_rows()
    )
    return replace(
        request,
        raw_rows=rows,
        output_dir=request.output_dir.parent / "baseline",
        link_output=request.link_output.parent / "baseline-link",
    )


def change_row(
    request: EmploymentSwapRequest, index: int = 0, **values: object
) -> EmploymentSwapRequest:
    """Plant one change in one raw row without mutating the original request."""
    rows = [dict(row) for row in request.raw_rows]
    rows[index].update(values)
    return replace(request, raw_rows=tuple(rows))


def drop_field(
    request: EmploymentSwapRequest, field: str, index: int = 0
) -> EmploymentSwapRequest:
    """Plant one raw row that lacks one contract field."""
    rows = [dict(row) for row in request.raw_rows]
    del rows[index][field]
    return replace(request, raw_rows=tuple(rows))


def read_header(path: Path) -> tuple[str, ...]:
    """The first CSV line as written, before any reader interprets a row."""
    with path.open(newline="", encoding="utf-8") as handle:
        return tuple(next(csv.reader(handle)))


def read_rows(path: Path) -> list[dict[str, str]]:
    """Read an invented output table."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def tree_bytes(folder: Path) -> dict[str, bytes]:
    """Every file under a folder by relative name, for byte-exact comparison."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def run_bytes(result: EmploymentSwapResult) -> dict[str, bytes]:
    """The feed, coverage, feed manifest, adapter manifest and linked outputs."""
    files = {
        "swap/" + name: payload
        for name, payload in tree_bytes(result.bundle.parent).items()
    }
    files.update(
        {
            "link/" + name: payload
            for name, payload in tree_bytes(result.link_output).items()
        }
    )
    return files


def assert_same_bytes(left: dict[str, bytes], right: dict[str, bytes]) -> None:
    """Two runs hold the same files and every file is byte-identical."""
    assert left, "empty"
    assert sorted(left) == sorted(right), "files"
    for name, payload in left.items():
        assert payload == right[name], "bytes"


def comparison_view(result: EmploymentSwapResult) -> dict:
    """Read only the outputs used by the distinct-records invariant."""
    return {
        "spells": read_rows(result.bundle / "employment_spell.csv"),
        "coverage": json.loads((result.bundle / "coverage.json").read_text()),
        "jobs": read_rows(result.link_output / "linked_job_month.csv"),
        "residents": read_rows(result.link_output / "linked_resident_month.csv"),
        "report": result.linkage_report,
    }


def _keys(rows: list[dict[str, str]], fields: tuple[str, ...]) -> list[tuple]:
    return sorted(tuple(row[field] for field in fields) for row in rows)


def assert_swap_invariants(left: dict, right: dict) -> None:
    """Same shape, grain keys, declared coverage and linkage; distinct records."""
    compared = compare_generated_and_swap(left["spells"], right["spells"])
    assert compared.same_schema, "schema"
    assert compared.same_shape, "shape"
    assert compared.records_differ, "values"
    assert _keys(left["spells"], SPELL_KEYS) == _keys(right["spells"], SPELL_KEYS), (
        "keys"
    )
    assert left["coverage"] == right["coverage"], "coverage"
    assert left["report"] == right["report"], "report"
    for table, fields in (("jobs", JOB_KEYS), ("residents", RESIDENT_KEYS)):
        assert left[table], "nonempty"
        assert right[table], "nonempty"
        assert _keys(left[table], fields) == _keys(right[table], fields), "linked-keys"
