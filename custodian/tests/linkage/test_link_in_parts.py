"""The join in parts writes the same bytes, refusals and guard as the whole join."""

from __future__ import annotations

import csv
import hashlib
import json
import stat
from collections.abc import Callable
from pathlib import Path

import pytest
from builders import person, write_parquet
from linkage_fixtures import (
    CELL_A,
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    L_TWO,
    P_JOINER,
    P_LEAVER,
    P_STAYER,
    P_TWO,
    REG_A,
    WORKER_NATIONALITIES,
    clean_world,
    link_work,
    one_establishment_world,
    register_rows,
    residence,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.conformance.schema_check import load_schema, parquet_type
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage import parts as parts_module
from eii_custodian.linkage.parts import link_in_parts
from eii_custodian.linkage.rows_on_disk import RowStore
from eii_custodian.linkage.tokens import keyed_token

OUTPUTS = (
    "linked_job_month.csv",
    "linked_resident_month.csv",
    "linkage_report.json",
)
# Captured from the present join on the six invented bundles, before any change.
BASELINE = {
    "plain": {
        "linked_job_month.csv": "41201cb079e9f8756ade16deed0ef3dba5cce053bdd023f08cb1b51d842a48b8",
        "linked_resident_month.csv": "0b834973248dd93fce8a713428b625fb3032d7ac5527c1606f792693826aa198",
        "linkage_report.json": "fe36a969878bf37d032b60fbda744d803b546509da23998cd51cd2f950d78b31",
    },
    "group_biweekly_doubled": {
        "linked_job_month.csv": "6b0ced4b255944dd96bb0a2a097ac9619bbc0da0aa02704c323d47659eaaa8a1",
        "linked_resident_month.csv": "bcd49bcda412a5c54e9b31c3e20c1bf104a4edcbe1215d70d6094d601431253f",
        "linkage_report.json": "003a8cee353d7576c94e0e078a2848f92a18ceaea409dc33ec1c8a924fa4375a",
    },
    "open_and_gaps": {
        "linked_job_month.csv": "f53d9f5335c3c54013ba7c8050adeeab25066f23a3eb06d6469fd7e0750a934c",
        "linked_resident_month.csv": "97935bd5b2221cb60725c326370ef084ffd00b280914f3fca1882a7c0e19e3bc",
        "linkage_report.json": "3769feb7ae806ec2c04c615c9ced05c68a63f0c2c85c01fbafaee14a2bb327fa",
    },
    "rejected_and_home": {
        "linked_job_month.csv": "41201cb079e9f8756ade16deed0ef3dba5cce053bdd023f08cb1b51d842a48b8",
        "linked_resident_month.csv": "0b834973248dd93fce8a713428b625fb3032d7ac5527c1606f792693826aa198",
        "linkage_report.json": "e45ede303b6105ceadd353c9f09b4f84b56495724035998d1f818131308131fa",
    },
    "mixed_months": {
        "linked_job_month.csv": "0feaab2281b517edc9c9a628c4cb6d1c09333457301f167fcd8d0d7fc8ce5a35",
        "linked_resident_month.csv": "befaa4c17d582e66f0b39e4f5b1c337d6be97c3c14c51f4f120cbfa71382ee3e",
        "linkage_report.json": "284bb8606710ba73abfa72d3a5255a7ff5b4d519fd5f548ce08444deda6068de",
    },
    "parquet": {
        "linked_job_month.csv": "0feaab2281b517edc9c9a628c4cb6d1c09333457301f167fcd8d0d7fc8ce5a35",
        "linked_resident_month.csv": "befaa4c17d582e66f0b39e4f5b1c337d6be97c3c14c51f4f120cbfa71382ee3e",
        "linkage_report.json": "284bb8606710ba73abfa72d3a5255a7ff5b4d519fd5f548ce08444deda6068de",
    },
}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sums(output: Path) -> dict[str, str]:
    return {name: _digest(output / name) for name in OUTPUTS}


def _as_parquet(bundle: Path, contract: str) -> None:
    listing = bundle / "feed_manifest.json"
    manifest = json.loads(listing.read_text(encoding="utf-8"))
    for item in manifest["tables"]:
        path = bundle / item["file"]
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            header = tuple(reader.fieldnames or ())
        schema = load_schema(contract, item["name"])
        types = {name: parquet_type(schema, name) for name in header}
        target = path.with_suffix(".parquet")
        write_parquet(target, header, rows, types)
        item["file"] = target.name
        item["format"] = "parquet"
        item["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
    listing.write_text(json.dumps(manifest), encoding="utf-8")


def _plain(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    return one_establishment_world(folder)


def _group(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    legal, sites, activities = register_rows(("2026-01",), group_for_one="")
    bundles = write_feeds(
        folder,
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[
            spell("2026-01", P_STAYER, E_B, occupation="2222"),
            spell("2026-01", P_STAYER, E_C, occupation="3333"),
        ],
        files=[
            salary_file(1, E_B, "2026-01", "1000.00", "2"),
            salary_file(2, E_C, "2026-01", "3000.00", "2"),
        ],
        records=[
            salary_record(
                1, "1", P_STAYER, frequency="B", days="4", net="400.00", basic="800.00"
            ),
            salary_record(
                1, "2", P_STAYER, frequency="B", days="6", net="600.00", basic="800.00"
            ),
            salary_record(2, "1", P_STAYER, net="3000.00", basic="2500.00"),
            salary_record(2, "2", P_STAYER, net="3100.00", basic="2500.00"),
        ],
        homes=[residence("2026-01", P_STAYER, "43")],
        period="2026-01/2026-01",
    )
    return bundles, shown_months(("2026-01",))


def _gaps(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    return one_establishment_world(
        folder,
        spells=[
            spell("2026-01", P_STAYER, E_A, end=""),
            spell("2026-01", P_LEAVER, E_A),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-01", "1500.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_JOINER),
            {
                **salary_record(3, "1", P_STAYER),
                "file_id": salary_file(3, E_A, "2026-01", "1.00", "1")["file_id"],
            },
        ],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
    )


def _rejected(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    return one_establishment_world(
        folder,
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell("2026-01", "N/A", E_A),
        ],
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-01", P_TWO, CELL_A),
        ],
    )


def _mixed(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    legal, sites, activities = register_rows()
    bundles = write_feeds(
        folder,
        legal=list(reversed(legal)),
        sites=list(reversed(sites)),
        activities=list(reversed(activities)),
        spells=[
            spell(
                "2026-02",
                P_TWO,
                E_B,
                occupation="2222",
                nationality="invented_group_beta",
            ),
            spell("2026-01", P_STAYER, E_A),
            spell("2026-02", P_JOINER, E_C, occupation="3333"),
            spell("2026-01", P_TWO, E_A),
            spell("2026-01", P_LEAVER, E_A, end="2026-01-31"),
            spell("2026-02", P_STAYER, E_A),
            spell(
                "2026-01",
                P_TWO,
                E_B,
                occupation="2222",
                nationality="invented_group_beta",
            ),
            spell("2026-02", P_TWO, E_A),
        ],
        files=[
            salary_file(5, E_C, "2026-02", "2500.00", "1"),
            salary_file(1, E_A, "2026-01", "9000.00", "3"),
            salary_file(3, E_A, "2026-02", "7100.00", "2"),
            salary_file(2, E_B, "2026-01", "1500.00", "1"),
            salary_file(4, E_B, "2026-02", "5000.00", "1"),
        ],
        records=[
            salary_record(4, "1", P_TWO, net="5000.00", basic="4100.00"),
            salary_record(1, "3", P_TWO, net="4000.00", basic="3200.00"),
            salary_record(5, "1", P_JOINER, net="2500.00", basic="2200.00"),
            salary_record(1, "1", P_STAYER, net="3000.00", basic="2500.00"),
            salary_record(3, "2", P_TWO, net="4000.00", basic="3200.00"),
            salary_record(2, "1", P_TWO, net="1500.00", basic="1400.00"),
            salary_record(1, "2", P_LEAVER, net="2000.00", basic="1800.00"),
            salary_record(3, "1", P_STAYER, net="3100.00", basic="2500.00"),
        ],
        homes=[
            residence("2026-02", P_TWO, "43"),
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-02", P_JOINER, "44"),
            residence("2026-01", P_TWO, "44"),
            residence("2026-01", P_LEAVER, "43"),
            residence("2026-02", P_STAYER, CELL_A),
        ],
    )
    return bundles, shown_months()


def _parquet(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = clean_world(folder)
    for contract, bundle in bundles.items():
        _as_parquet(bundle, contract)
    return bundles, structure


WORLDS: dict[
    str, Callable[[Path], tuple[dict[str, Path], tuple[RegisterMonth, ...]]]
] = {
    "plain": _plain,
    "group_biweekly_doubled": _group,
    "open_and_gaps": _gaps,
    "rejected_and_home": _rejected,
    "mixed_months": _mixed,
    "parquet": _parquet,
}


def _link(
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
    output: Path,
    rows_in_part: int | None = None,
) -> object:
    if rows_in_part is None:
        return link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    return link_in_parts(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        rows_in_part,
        work_parent=link_work(output),
    )


def _reason(
    tmp_path: Path,
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
    rows_in_part: int = 1,
) -> str:
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        _link(bundles, structure, output, rows_in_part)
    assert not output.exists() or list(output.iterdir()) == []
    return caught.value.reason


@pytest.mark.parametrize("name", tuple(WORLDS))
@pytest.mark.parametrize("rows_in_part", [None, 1, 2])
def test_same_bytes_as_the_present_join(
    tmp_path: Path, name: str, rows_in_part: int | None
) -> None:
    """Each invented bundle writes the three files of the captured present join."""
    bundles, structure = WORLDS[name](tmp_path / "in")
    output = tmp_path / "out"
    _link(bundles, structure, output, rows_in_part)
    assert _sums(output) == BASELINE[name]


def test_small_parts_never_hold_a_whole_big_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With one row in a part, no hold of a big table exceeds the largest part."""
    held: list[int] = []
    real = parts_module.assemble

    def counted(loaded: object) -> object:
        for table in parts_module.BIG_TABLES:
            held.append(len(getattr(loaded, table)))
        return real(loaded)

    monkeypatch.setattr(parts_module, "assemble", counted)
    bundles, structure = _mixed(tmp_path / "in")
    _link(bundles, structure, tmp_path / "out", 1)
    assert held
    # A person with two jobs in one month keeps both rows in one part.
    # A whole table would hold every spell of the mixed world at once.
    assert max(held) < 8
    assert max(held) <= 2


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _refusal_hash(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(tmp_path / "hash" / "in")
    table = bundles["employment.v1"] / "employment_spell.csv"
    table.write_bytes(table.read_bytes() + b"\n")
    return ("HASH_MISMATCH", bundles, structure)


def _refusal_header(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(
        tmp_path / "header" / "in",
        extra_columns={"wages.v1": {"salary_record": ("worker_bank",)}},
    )
    return ("HEADER_OUTSIDE_SCHEMA", bundles, structure)


def _refusal_shape(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(tmp_path / "shape" / "in")
    path = bundles["wages.v1"] / "salary_record.csv"
    path.write_text("", encoding="utf-8")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    return ("ROW_SHAPE", bundles, structure)


def _refusal_money(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(
        tmp_path / "money" / "in",
        records=[salary_record(1, "1", P_STAYER, net="1e2")],
    )
    return ("MONEY_TEXT", bundles, structure)


def _refusal_days(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(
        tmp_path / "days" / "in",
        records=[salary_record(1, "1", P_STAYER, days="1e1")],
    )
    return ("WORKING_DAYS", bundles, structure)


def _refusal_period(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(
        tmp_path / "period" / "in",
        spells=[spell("2026-13", P_STAYER, E_A)],
    )
    return ("PERIOD_SHAPE", bundles, structure)


def _refusal_ambiguous(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "ambig" / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_B)],
        files=[salary_file(1, L_TWO, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "43")],
        period="2026-01/2026-01",
    )
    return ("AMBIGUOUS_REGISTRATION", bundles, shown_months(("2026-01",)))


def _refusal_unshown(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "unshown" / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    return (
        "UNSHOWN_LEGAL_ENTITY",
        bundles,
        shown_months(("2026-01",), legal=((L_TWO, frozenset({E_B})),)),
    )


def _refusal_duplicate_home(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(
        tmp_path / "duphome" / "in",
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-01", P_STAYER, "43"),
        ],
    )
    return ("DUPLICATE_RESIDENT_MONTH", bundles, structure)


def _refusal_closed(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(tmp_path / "closed" / "in")
    path = bundles["employment.v1"] / "employment_spell.csv"
    text = path.read_text(encoding="utf-8").replace(
        "invented_group_alpha", "not_a_group"
    )
    path.write_text(text, encoding="utf-8")
    _set_hash(bundles["employment.v1"], "employment_spell.csv")
    return ("SCHEMA_REJECTED", bundles, structure)


def _refusal_missing(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(tmp_path / "missing" / "in")
    del bundles["wages.v1"]
    return ("MISSING_BUNDLE", bundles, structure)


def _refusal_repeated_register(
    tmp_path: Path,
) -> tuple[str, dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles, structure = one_establishment_world(tmp_path / "reg" / "in")
    path = bundles["business_register.v1"] / "establishment.csv"
    rows = list(csv.reader(path.open(encoding="utf-8", newline="")))
    copied = list(rows[1])
    rows.append(copied)
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    _set_hash(bundles["business_register.v1"], "establishment.csv")
    return ("DUPLICATE_ESTABLISHMENT_MONTH", bundles, structure)


_REFUSAL_CASES = (
    _refusal_hash,
    _refusal_header,
    _refusal_shape,
    _refusal_money,
    _refusal_days,
    _refusal_period,
    _refusal_ambiguous,
    _refusal_unshown,
    _refusal_duplicate_home,
    _refusal_closed,
    _refusal_missing,
    _refusal_repeated_register,
)


@pytest.mark.parametrize("index", range(12))
def test_every_present_refusal_keeps_its_word(tmp_path: Path, index: int) -> None:
    """Each closed word the present tests reach is the same with one row in a part."""
    reason, bundles, structure = _REFUSAL_CASES[index](tmp_path)
    assert _reason(tmp_path / f"case{index}", bundles, structure, 1) == reason


def test_earlier_stage_wins_even_when_its_month_is_later(tmp_path: Path) -> None:
    """Closed values of a later month beat assembly of an earlier month."""
    legal, sites, activities = register_rows()
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell(
                "2026-02",
                P_STAYER,
                E_A,
                nationality="not_a_group",
            ),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-02", "3000.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER, net="30,00"),
            salary_record(2, "1", P_STAYER),
        ],
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-02", P_STAYER, CELL_A),
        ],
    )
    assert _reason(tmp_path, bundles, shown_months(), 1) == "SCHEMA_REJECTED"


def _two_month(folder: Path) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    return one_establishment_world(
        folder,
        months=("2026-01", "2026-02"),
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell("2026-02", P_LEAVER, E_A),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-02", "3000.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER),
            salary_record(2, "1", P_LEAVER),
        ],
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-02", P_LEAVER, CELL_A),
        ],
    )


def test_guard_stage_beats_doubled_rows_of_an_earlier_month(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later-month raw identifier wins over an earlier-month doubled row."""
    real = parts_module.assemble

    def plant(loaded: object) -> object:
        built = real(loaded)
        jobs = list(built.jobs)
        marks = list(built.job_marks)
        if any(job.month == "2026-01" for job in jobs) and jobs:
            jobs.append(jobs[0])
            marks.append(marks[0])
        planted = []
        for job in jobs:
            if job.month == "2026-02":
                planted.append(
                    job.__class__(**{**job.__dict__, "occupation": P_STAYER})
                )
            else:
                planted.append(job)
        return built.__class__(
            **{**built.__dict__, "jobs": tuple(planted), "job_marks": tuple(marks)}
        )

    monkeypatch.setattr(parts_module, "assemble", plant)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "RAW_IDENTIFIER"


def test_guard_sees_identifiers_of_the_whole_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A first-month identifier planted in a last-month cell of another range is refused."""
    real = parts_module.assemble

    def plant(loaded: object) -> object:
        built = real(loaded)
        jobs = []
        for job in built.jobs:
            if job.month == "2026-02":
                jobs.append(job.__class__(**{**job.__dict__, "occupation": "AA0001ZZ"}))
            else:
                jobs.append(job)
        return built.__class__(**{**built.__dict__, "jobs": tuple(jobs)})

    monkeypatch.setattr(parts_module, "assemble", plant)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "RAW_IDENTIFIER"


def test_marks_stay_with_their_own_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registration equal to one row's pay is exempt only on that marked row."""
    real = parts_module.assemble

    def plant(loaded: object) -> object:
        built = real(loaded)
        jobs = []
        marks = []
        for job, mark in zip(built.jobs, built.job_marks, strict=True):
            if job.person == keyed_token(INVENTED_LINK_KEY, "person", P_TWO):
                jobs.append(
                    job.__class__(
                        **{
                            **job.__dict__,
                            "has_wage": False,
                            "net_text": "",
                            "basic_text": "",
                            "extra_text": "",
                            "deductions_text": "",
                            "days_text": "",
                        }
                    )
                )
                marks.append(frozenset(item for item in mark if item != "net_salary"))
            else:
                jobs.append(job)
                marks.append(mark)
        return built.__class__(
            **{**built.__dict__, "jobs": tuple(jobs), "job_marks": tuple(marks)}
        )

    monkeypatch.setattr(parts_module, "assemble", plant)
    legal, sites, activities = register_rows(("2026-01",))
    sites = [
        {**row, "registration_number": "3000.00"}
        if row["establishment_id"] == E_A
        else row
        for row in sites
    ]
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell("2026-01", P_TWO, E_A),
        ],
        files=[salary_file(1, E_A, "2026-01", "6000.00", "2")],
        records=[
            salary_record(1, "1", P_STAYER),
            salary_record(1, "2", P_TWO),
        ],
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-01", P_TWO, CELL_A),
        ],
        period="2026-01/2026-01",
    )
    output = tmp_path / "out"
    link_in_parts(
        bundles,
        shown_months(("2026-01",)),
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        8,
        work_parent=link_work(output),
    )
    assert (output / "linked_job_month.csv").is_file()


def test_guard_sees_registration_of_the_whole_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registration number planted in a last-month text cell is refused."""
    real = parts_module.assemble

    def plant(loaded: object) -> object:
        built = real(loaded)
        jobs = []
        for job in built.jobs:
            if job.month == "2026-02":
                jobs.append(job.__class__(**{**job.__dict__, "nationality": REG_A}))
            else:
                jobs.append(job)
        return built.__class__(**{**built.__dict__, "jobs": tuple(jobs)})

    monkeypatch.setattr(parts_module, "assemble", plant)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "RAW_IDENTIFIER"


def test_guard_sees_unkeyed_hash_of_the_whole_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unkeyed hash of a first-month identifier planted as a last-month token is refused."""
    real = parts_module.assemble
    bare = hashlib.sha256(normalise(P_STAYER).encode()).hexdigest()

    def plant(loaded: object) -> object:
        built = real(loaded)
        jobs = []
        for job in built.jobs:
            if job.month == "2026-02":
                jobs.append(job.__class__(**{**job.__dict__, "person": bare}))
            else:
                jobs.append(job)
        return built.__class__(**{**built.__dict__, "jobs": tuple(jobs)})

    monkeypatch.setattr(parts_module, "assemble", plant)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "UNKEYED_HASH"


def test_guard_sees_a_doubled_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A doubled job-month planted after assembly is refused."""
    real = parts_module.assemble

    def plant(loaded: object) -> object:
        built = real(loaded)
        if not built.jobs:
            return built
        jobs = (*built.jobs, built.jobs[0])
        marks = (*built.job_marks, built.job_marks[0])
        return built.__class__(**{**built.__dict__, "jobs": jobs, "job_marks": marks})

    monkeypatch.setattr(parts_module, "assemble", plant)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "DUPLICATE_JOB_MONTH"


def _work_folders(parent: Path) -> list[Path]:
    if not parent.exists():
        return []
    return [
        path
        for path in parent.rglob("*")
        if path.is_dir()
        and len(path.name) == 32
        and all(c in "0123456789abcdef" for c in path.name)
    ]


def test_work_folder_is_gone_after_success_and_holds_no_raw_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While the join runs the work folder is private and holds tokens only."""
    seen: dict[str, object] = {}

    real = parts_module._split_ranges

    def look(store: RowStore, *given: object) -> object:
        found = real(store, *given)
        folder = store.folder
        seen["mode"] = stat.S_IMODE(folder.stat().st_mode)
        files = [path for path in folder.rglob("*") if path.is_file()]
        seen["file_modes"] = {stat.S_IMODE(path.stat().st_mode) for path in files}
        blob = b"".join(path.read_bytes() for path in files)
        seen["raw_person"] = P_STAYER.encode() in blob
        seen["raw_reg"] = REG_A.encode() in blob
        seen["key"] = INVENTED_LINK_KEY in blob
        return found

    monkeypatch.setattr(parts_module, "_split_ranges", look)
    bundles, structure = one_establishment_world(tmp_path / "in")
    link_in_parts(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        1,
        work_parent=link_work(tmp_path / "out"),
    )
    assert seen["mode"] == 0o700
    assert seen["file_modes"] == {0o600}
    assert seen["raw_person"] is False
    assert seen["raw_reg"] is False
    assert seen["key"] is False
    assert _work_folders(tmp_path) == []


@pytest.mark.parametrize(
    "stage",
    ["loading", "structure", "closed", "assembly", "guard", "doubled", "writing"],
)
def test_work_folder_is_gone_after_each_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    """After a refusal or a writing error the work folder and outputs are gone."""
    foreign = tmp_path / "kept-by-another"
    foreign.write_text("stay\n", encoding="utf-8")
    if stage == "loading":
        bundles, structure = one_establishment_world(tmp_path / "in")
        table = bundles["employment.v1"] / "employment_spell.csv"
        table.write_bytes(table.read_bytes() + b"\n")
    elif stage == "structure":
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
        structure = shown_months(("2026-01",), legal=((L_TWO, frozenset({E_B})),))
    elif stage == "closed":
        bundles, structure = one_establishment_world(tmp_path / "in")
        path = bundles["employment.v1"] / "employment_spell.csv"
        text = path.read_text(encoding="utf-8").replace(
            "invented_group_alpha", "not_a_group"
        )
        path.write_text(text, encoding="utf-8")
        _set_hash(bundles["employment.v1"], "employment_spell.csv")
    elif stage == "assembly":
        bundles, structure = one_establishment_world(
            tmp_path / "in",
            records=[salary_record(1, "1", P_STAYER, net="30,00")],
        )
    elif stage == "guard":
        bundles, structure = one_establishment_world(tmp_path / "in")
        path = bundles["business_register.v1"] / "establishment.csv"
        text = path.read_text(encoding="utf-8").replace(REG_A, "invented_group_alpha")
        path.write_text(text, encoding="utf-8")
        _set_hash(bundles["business_register.v1"], "establishment.csv")
    elif stage == "doubled":
        bundles, structure = one_establishment_world(tmp_path / "in")
        real = parts_module.assemble

        def plant(loaded: object) -> object:
            built = real(loaded)
            if not built.jobs:
                return built
            jobs = (*built.jobs, built.jobs[0])
            marks = (*built.job_marks, built.job_marks[0])
            return built.__class__(
                **{**built.__dict__, "jobs": jobs, "job_marks": marks}
            )

        monkeypatch.setattr(parts_module, "assemble", plant)
    else:
        bundles, structure = one_establishment_world(tmp_path / "in")

        def fail(made: object, header: tuple[str, ...], rows: object) -> None:
            raise OSError(13, "denied", str(made))

        monkeypatch.setattr("eii_custodian.linkage.publish._write_csv", fail)
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        link_in_parts(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            1,
            work_parent=link_work(output),
        )
    assert (
        caught.value.reason
        == {
            "loading": "HASH_MISMATCH",
            "structure": "UNSHOWN_LEGAL_ENTITY",
            "closed": "SCHEMA_REJECTED",
            "assembly": "MONEY_TEXT",
            "guard": "RAW_IDENTIFIER",
            "doubled": "DUPLICATE_JOB_MONTH",
            "writing": "IO_FAILURE",
        }[stage]
    )
    assert _work_folders(tmp_path) == []
    assert not output.exists() or list(output.iterdir()) == []
    assert foreign.read_text(encoding="utf-8") == "stay\n"


def test_link_still_returns_the_report(tmp_path: Path) -> None:
    """The public join keeps its name and returns the count report."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    assert report.linked_job_months == 1
    token = keyed_token(INVENTED_LINK_KEY, "person", P_STAYER)
    text = (tmp_path / "out" / "linked_job_month.csv").read_text(encoding="utf-8")
    assert token in text


def _many_people(
    folder: Path, people: int = 12
) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    """Two months of many persons, all at one company."""
    months, persons = ("2026-01", "2026-02"), [person(n + 1) for n in range(people)]
    numbered = [(k + 1, month) for k, month in enumerate(months)]
    return one_establishment_world(
        folder,
        months=months,
        spells=[spell(month, person, E_A) for month in months for person in persons],
        files=[
            salary_file(k, E_A, month, f"{3000 * people}.00", str(people))
            for k, month in numbered
        ],
        records=[
            salary_record(k, str(n + 1), person)
            for k, _month in numbered
            for n, person in enumerate(persons)
        ],
        homes=[
            residence(month, person, CELL_A) for month in months for person in persons
        ],
    )


def test_each_month_is_cut_by_its_own_count_and_meets_its_own_register(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cost must not grow with months times ranges times the whole register."""
    seen: list[tuple[set[str], set[str], int]] = []
    real = parts_module.assemble

    def looking(loaded: object) -> object:
        big = [row for name in parts_module.BIG_TABLES for row in getattr(loaded, name)]
        seen.append(
            (
                {row["as_of_date"][:7] for row in loaded.establishment},
                {row["salary_month"] for row in loaded.salary_file},
                len(big),
            )
        )
        return real(loaded)

    monkeypatch.setattr(parts_module, "assemble", looking)
    bundles, structure = _many_people(tmp_path / "in")
    # 12 persons with a job, a pay row and a home: 36 rows in each month.
    _link(bundles, structure, tmp_path / "out", 12)
    assert len(seen) == 2 * 3
    for sites, files, _rows in seen:
        assert sites == files and len(sites) == 1
    assert sum(rows for _sites, _files, rows in seen) == 2 * 36


def test_identifiers_are_prepared_once_for_all_parts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    real = parts_module.seen_forms

    def counted(*given: frozenset[str]) -> object:
        calls.append(len(given[0]))
        return real(*given)

    monkeypatch.setattr(parts_module, "seen_forms", counted)
    bundles, structure = _many_people(tmp_path / "in")
    _link(bundles, structure, tmp_path / "out", 1)
    assert len(calls) == 1


def test_used_rows_leave_the_disk_while_the_join_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Used inputs and marks leave disk before staging, then linked parts leave."""
    left: dict[str, list[str]] = {}
    assembling, writing = parts_module._assemble_parts, parts_module.write_outputs
    stores: list[RowStore] = []

    def names(store: RowStore) -> list[str]:
        return sorted({path.name.split(".")[0] for path in store.folder.iterdir()})

    def assembly(store: RowStore, *given: object) -> object:
        stores.append(store)
        result = assembling(store, *given)
        left["after the guard"] = names(store)
        return result

    def writes(*given: object, **named: object) -> object:
        left["before the writing"] = names(stores[0])
        found = writing(*given, **named)
        left["after the writing"] = (
            [] if not stores[0].folder.exists() else names(stores[0])
        )
        return found

    monkeypatch.setattr(parts_module, "_assemble_parts", assembly)
    monkeypatch.setattr(parts_module, "write_outputs", writes)
    bundles, structure = _many_people(tmp_path / "in")
    _link(bundles, structure, tmp_path / "out", 12)
    expected = ["linked_job_month", "linked_resident_month"]
    assert left["after the guard"] == expected
    assert left["before the writing"] == expected
    assert not any("marks" in name for name in left["after the guard"])
    assert left["after the writing"] == []


def test_pay_file_of_a_month_without_any_row_is_still_judged(tmp_path: Path) -> None:
    """Its employer has two establishments, and nobody was paid by it."""
    legal, sites, activities = register_rows()
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, L_TWO, "2026-02", "3000.00", "1"),
        ],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
    )
    assert _reason(tmp_path, bundles, shown_months(), 1) == "AMBIGUOUS_REGISTRATION"


@pytest.mark.parametrize(
    "step", ("make", "open", "write", "close", "read", "drop", "remove")
)
def test_disk_error_is_the_closed_word_without_a_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    from eii_custodian.release import work_folder as work

    def fails(*_given: object, **_named: object) -> object:
        raise OSError(28, "no room", str(tmp_path / "invented-name"))

    parent = link_work(tmp_path / "out")
    store = None if step == "make" else RowStore(parent)
    with monkeypatch.context() as patched:
        if step == "make":
            patched.setattr(work.os, "mkdir", fails)
        elif step == "open":
            patched.setattr(work.WorkFolder, "new_part", fails)
        elif step == "write":
            patched.setattr(work, "_write_all", fails)
        elif step == "close":
            real = work.PartWriter.__exit__

            def close(writer: object, *given: object) -> None:
                real(writer, *given)
                fails()

            patched.setattr(work.PartWriter, "__exit__", close)
        with pytest.raises(LinkageRefusal, match=r"^IO_FAILURE$") as caught:
            if store is None:
                RowStore(parent)
            else:
                store.append("residence", "2026-01", 0, {"person_id": "token"})
                store.flush()
                if step == "read":
                    patched.setattr(work.WorkFolder, "read_part", fails)
                    list(store.rows("residence", "2026-01", 0))
                elif step == "drop":
                    patched.setattr(work.WorkFolder, "drop_part", fails)
                    store.drop("residence", "2026-01", 0)
                elif step == "remove":
                    patched.setattr(work.WorkFolder, "release", fails)
                    if not store.remove():
                        parts_module._release(store)
    assert caught.value.reason == "IO_FAILURE"
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert "invented-name" not in repr(caught.value)
    if store is not None and step != "remove":
        assert store.remove()
    assert list(parent.iterdir()) == []


def test_store_gives_back_what_it_got_and_never_mixes_columns(tmp_path: Path) -> None:
    """Months that a feed spells oddly stay apart and never lead out of the folder."""
    store = RowStore(link_work(tmp_path / "out"))
    months = ("2026-01", "2026/01", "../../2026", "x" * 300)
    for month in months:
        store.append("roundtrip", month, None, {"a": month, "b": 'q",\n\u0663'})
    store.flush()
    for month in months:
        rows = [{"a": month, "b": 'q",\n\u0663'}]
        assert list(store.rows("roundtrip", month, None)) == rows
    assert {path.parent for path in tmp_path.rglob("*") if path.is_file()} == {
        store.folder
    }
    store.append("roundtrip", "2026-03", 0, {"a": "1", "b": "2"})
    with pytest.raises(LinkageRefusal, match=r"^IO_FAILURE$"):
        store.append("roundtrip", "2026-03", 0, {"b": "2", "a": "1"})
    assert list(store.rows("residence", "2026-04", 0)) == []
    assert store.remove()


def test_work_folder_that_stays_is_told(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.release import work_folder as work

    def stays(*_given: object, **_named: object) -> bool:
        return False

    store = RowStore(link_work(tmp_path / "out"))
    with monkeypatch.context() as patched:
        patched.setattr(work.WorkFolder, "_folder_gone", stays)
        assert store.remove() is False
    assert store.remove() is False
    store.folder.rmdir()
    bundles, structure = one_establishment_world(tmp_path / "in")
    monkeypatch.setattr(work.WorkFolder, "_folder_gone", stays)
    with pytest.raises(LinkageRefusal, match=r"^IO_FAILURE$") as caught:
        link_in_parts(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            tmp_path / "out",
            WORKER_NATIONALITIES,
            1,
            work_parent=link_work(tmp_path / "out"),
        )
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert list((tmp_path / "out").iterdir()) == []


@pytest.mark.parametrize(
    "column", ["housing_class", "occupation_code", "nationality_group"]
)
@pytest.mark.parametrize("form", ["raw", "upper", "wide", "dash", "hash", "body"])
def test_every_write_keeps_forbidden_text_in_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, column: str, form: str
) -> None:
    """The whole-run set protects even a value first named in a later month."""
    value = P_LEAVER
    if form == "upper":
        value = value.upper()
    elif form == "wide":
        value = "".join(
            chr(ord(c) + 0xFEE0) if 33 <= ord(c) <= 126 else c for c in value
        )
    elif form == "dash":
        value = value.replace("-", "\u2011")
    elif form == "hash":
        value = hashlib.sha256(normalise(value).encode()).hexdigest()
    elif form == "body":
        value = normalise(value).split("-")[2]
    bundles, structure = _two_month(tmp_path / "in")
    table = "residence" if column == "housing_class" else "employment_spell"
    contract = "residence.v1" if table == "residence" else "employment.v1"
    path = bundles[contract] / (table + ".csv")
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header, rows = tuple(reader.fieldnames or ()), list(reader)
    rows[0][column] = value
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    _set_hash(bundles[contract], path.name)
    original = RowStore.flush
    looked: list[bool] = []

    def look(store: RowStore) -> None:
        original(store)
        for part in store.folder.iterdir():
            text = part.read_text(encoding="utf-8")
            for line in text.splitlines():
                cells = json.loads(line)
                assert value not in cells, "forbidden cell reached the disk"
        looked.append(True)

    monkeypatch.setattr(RowStore, "flush", look)
    try:
        _link(bundles, structure, tmp_path / "out", 1)
    except LinkageRefusal as error:
        expected = "RAW_IDENTIFIER" if column == "housing_class" else "SCHEMA_REJECTED"
        if form == "hash" and column == "housing_class":
            expected = "SCHEMA_REJECTED"
        assert error.reason == expected
    else:
        raise AssertionError("the linked forbidden cell was accepted")
    assert looked


@pytest.mark.parametrize("damage", ["gone", "cut", "changed", "replaced"])
def test_a_written_part_is_never_empty_or_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    original = parts_module._split_ranges

    def hurt(store: RowStore, *given: object) -> object:
        found = original(store, *given)
        path = next(
            p for p in store.folder.iterdir() if p.name.startswith("residence.")
        )
        raw = path.read_bytes()
        if damage == "gone":
            path.unlink()
        elif damage == "cut":
            path.write_bytes(raw[: raw.index(b"\n") + 1])
        elif damage == "changed":
            path.write_bytes(raw.replace(b"family_housing", b"labour_accommodation"))
        else:
            path.unlink()
            path.write_bytes(raw)
        return found

    monkeypatch.setattr(parts_module, "_split_ranges", hurt)
    bundles, structure = one_establishment_world(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "IO_FAILURE"


def test_non_utf8_beats_a_bad_header_beyond_first_block(tmp_path: Path) -> None:
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["employment.v1"] / "employment_spell.csv"
    path.write_bytes(b"bank_column\n" + b"x" * (1024 * 1024 + 3) + b"\xff\n")
    _set_hash(bundles["employment.v1"], path.name)
    assert _reason(tmp_path, bundles, structure, 1) == "ROW_SHAPE"


def test_link_requires_an_explicit_work_parent() -> None:
    import inspect

    for function in (link, link_in_parts):
        parameter = inspect.signature(function).parameters.get("work_parent")
        assert parameter is not None, "the caller must select the work parent"
        assert parameter.kind == inspect.Parameter.KEYWORD_ONLY
        assert parameter.default is inspect.Parameter.empty


def test_guard_fault_waits_for_later_assembly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    real = parts_module.assemble

    def planted(loaded: object) -> object:
        built = real(loaded)
        if any(job.month == "2026-02" for job in built.jobs):
            raise LinkageRefusal("MONEY_TEXT")
        return replace(
            built, jobs=tuple(replace(job, occupation=P_LEAVER) for job in built.jobs)
        )

    monkeypatch.setattr(parts_module, "assemble", planted)
    bundles, structure = _two_month(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "MONEY_TEXT"


def test_one_header_check_also_covers_empty_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = parts_module.linked_header

    def bad(table: str) -> tuple[str, ...]:
        return (*real(table), "person_name")

    monkeypatch.setattr(parts_module, "linked_header", bad)
    bundles, structure = one_establishment_world(
        tmp_path / "in", spells=[], records=[], homes=[]
    )
    assert _reason(tmp_path, bundles, structure, 1) == "FORBIDDEN_ATTRIBUTE"


def test_first_reading_writes_no_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = parts_module._first_walk

    def look(*given: object, **named: object) -> object:
        walk = real(*given, **named)
        assert not [
            p
            for p in tmp_path.rglob("*")
            if p.is_file() and "in" not in p.relative_to(tmp_path).parts
        ], "the first reading wrote rows"
        return walk

    monkeypatch.setattr(parts_module, "_first_walk", look)
    bundles, structure = _two_month(tmp_path / "in")
    _link(bundles, structure, tmp_path / "out", 1)


def test_work_folder_goes_before_a_final_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.linkage import publish

    placed: list[Path] = []
    real = publish.place_staged

    def place(source: Path, destination: Path) -> None:
        placed.append(destination)
        real(source, destination)

    monkeypatch.setattr(publish, "place_staged", place)
    monkeypatch.setattr(RowStore, "remove", lambda _self: False)
    bundles, structure = _plain(tmp_path / "in")
    assert _reason(tmp_path, bundles, structure, 1) == "IO_FAILURE"
    assert placed == [], "a final name was given before work cleanup"


@pytest.mark.parametrize("at", ["staging", "published"])
def test_rollback_keeps_a_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    from eii_custodian.linkage import publish

    held: list[Path] = []
    real_write, real_place = publish._write_csv, publish.place_staged

    def replace_name(path: Path) -> None:
        other = path.with_name("foreign")
        other.write_bytes(b"another writer\n")
        other.replace(path)
        held.append(path)

    def write(made: object, header: tuple[str, ...], rows: object) -> None:
        real_write(made, header, rows)
        if at == "staging":
            replace_name(made.path)
            raise OSError("invented write failure")

    def place(source: Path, destination: Path) -> None:
        if held:
            raise OSError("invented publication failure")
        real_place(source, destination)
        replace_name(destination)

    monkeypatch.setattr(publish, "_write_csv", write)
    if at == "published":
        monkeypatch.setattr(publish, "place_staged", place)
    bundles, structure = _plain(tmp_path / "in")
    with pytest.raises(LinkageRefusal, match=r"^IO_FAILURE$"):
        _link(bundles, structure, tmp_path / "out", 1)
    assert held and held[0].exists(), "the file of another writer was removed"
    assert held[0].read_bytes() == b"another writer\n"


def test_previous_part_rows_die_before_the_next_assembly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import weakref

    previous: list[weakref.ReferenceType[object]] = []
    real = parts_module.assemble

    def watch(loaded: object) -> object:
        assert all(ref() is None for ref in previous), "previous part rows survived"
        built = real(loaded)
        previous[:] = [weakref.ref(row) for row in (*built.jobs, *built.residents)]
        return built

    monkeypatch.setattr(parts_module, "assemble", watch)
    bundles, structure = _two_month(tmp_path / "in")
    _link(bundles, structure, tmp_path / "out", 100)
