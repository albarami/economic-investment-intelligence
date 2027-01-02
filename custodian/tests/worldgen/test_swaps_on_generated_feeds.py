"""Invented source-shaped swaps of one generated month, with the other feeds kept.

The whole window is generated once. Each case copies those paths, exchanges the
last month of one feed, and runs the ordinary check and the ordinary linkage.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_homes_address import VERSION, _handed
from custodian.tests.worldgen.test_homes_months import CELL_A, CELL_B
from custodian.tests.worldgen.test_month_feed import GROUPS
from custodian.tests.worldgen.test_month_feed import rows as job_rows
from custodian.tests.worldgen.test_wages_on_month_output import paid
from custodian.tests.worldgen.test_window_linkage import (
    Window,
    generate,
    invented_walk,
    linked,
    shown_owners,
    table,
    unlinked,
)
from custodian.tests.worldgen.test_window_rows import PAY, assert_whole_rows, token
from employment_swap_fixture import PRODUCED_AT, tree_bytes
from employment_swap_fixture import SEED as JOB_SEED
from linkage_fixtures import INVENTED_LINK_KEY, link_work
from residence_swap_fixture import SEED as HOME_SEED
from wage_swap_fixture import SEED as PAY_SEED

from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.worldgen.adapters.employment_swap import (
    EmploymentSwapRequest,
    inject_employment_swap,
)
from eii_custodian.worldgen.adapters.residence_swap import (
    OriginMarker,
    RawAddressResidence,
    RawResidence,
    SwapLineage,
    SwapRefusal,
    SwapRequest,
    default_lineage,
    default_marker,
    inject_residence_swap,
)
from eii_custodian.worldgen.adapters.wage_swap import (
    RawWageFixture,
    WageSwapRequest,
    inject_wage_swap,
)
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.residence.address import AddressMap, AddressRow
from eii_custodian.worldgen.wages.feed import WINDOW

LAST = WINDOW[-1]
PERIOD = f"{WINDOW[0]}/{WINDOW[-1]}"
NAT = NationalityList(values=GROUPS.keys)
STRANGER = IdentifierSequence("invented-swap-stranger", "P").next()
HOME_TEXT, PLACEABLE = "INVENTED BLOCK LABEL", "INVENTED PLACEABLE LABEL"
UNPLACEABLE, AMBIGUOUS = "INVENTED UNPLACEABLE LABEL", "INVENTED TWO PLACE LABEL"
HOME_OF_CELL = {
    str(CELL_A): ("INVZ-QUARTZ", "INVS-PLUMED", "INVB-VELVET"),
    str(CELL_B): ("INVZ-COBALT", "INVS-ORCHID", "INVB-ZEPHYR"),
}
UNKNOWN_HOME = ("INVZ-TOPAZZ", "INVS-MARBLE", "INVB-WILLOW")
TWO_CELL_HOME = ("INVZ-AMBERS", "INVS-CEDARS", "INVB-LINENS")
EMPTY_MAP = AddressMap(VERSION, "", ())
HOUSING = {
    "family_housing": "family",
    "labour_accommodation": "labour",
    "institution": "institution",
    "unknown": "unknown",
}
JOB_MARK = OriginMarker("synthetic", "employment_swap", "1")
PAY_MARK = OriginMarker("synthetic", "wage_swap", "1")
JOB_LINEAGE = SwapLineage(
    "Synthetic", "employment_swap", "1", "invented_employment_swap"
)
PAY_LINEAGE = SwapLineage("Synthetic", "wage_swap", "1", "invented_wage_swap")
COMPANIONS = {
    "employment": ("residence.v1", "wages.v1"),
    "wages": ("employment.v1", "residence.v1"),
    "residence": ("employment.v1", "wages.v1"),
}
JOB_COLS = {
    "employment": frozenset(),
    "wages": frozenset({"basic_salary", "net_salary"}),
    "residence": frozenset(),
}
HOME_COLS = {
    "employment": frozenset(),
    "wages": frozenset({"net_salary"}),
    "residence": frozenset({"residence_cell"}),
}


def copy_case(window: Window, folder: Path) -> Window:
    shutil.copytree(window.root, folder)
    bundles = {
        name: folder / path.relative_to(window.root)
        for name, path in window.bundles.items()
    }
    return replace(window, root=folder, bundles=bundles)


def coverage_of(bundle: Path) -> dict[str, object]:
    return json.loads((bundle / "coverage.json").read_text(encoding="utf-8"))


def invented_jobs(made: Window) -> tuple[dict[str, str | None], ...]:
    rows = []
    for row in job_rows(made.root):
        item: dict[str, str | None] = dict(row)
        if item["reference_month"] == LAST:
            item["occupation_text"] = "invented swap title " + row["occupation_text"]
            if row["spell_start"].endswith("-01"):
                item["spell_start"] = row["spell_start"][:-2] + "02"
            item["gender"] = None
        rows.append(item)
    return tuple(rows)


def invented_pay(made: Window) -> tuple[RawWageFixture, dict[tuple[str, str], dict]]:
    files = table(made.bundles["wages.v1"] / "salary_file.csv")
    records = table(made.bundles["wages.v1"] / "salary_record.csv")
    month_of = {row["file_id"]: row["salary_month"] for row in files}
    site_of = {row["file_id"]: row["employer_establishment_id"] for row in files}
    expected: dict[tuple[str, str], dict] = {}
    written, totals = [], {}
    for row in records:
        item = dict(row)
        if month_of[item["file_id"]] == LAST:
            basic = Decimal(item["basic_salary"]) + Decimal("10.00")
            item["basic_salary"] = f"{basic:.2f}"
            net = basic + Decimal(item["extra_income"]) - Decimal(item["deductions"])
            item["net_salary"] = f"{net:.2f}"
            expected[site_of[item["file_id"]], item["person_id"]] = item
        written.append(item)
        totals[item["file_id"]] = totals.get(item["file_id"], Decimal(0)) + Decimal(
            item["net_salary"]
        )
    headed = []
    for row in files:
        item = dict(row)
        if item["salary_month"] == LAST:
            item["total_salaries"] = f"{totals[item['file_id']]:.2f}"
        headed.append(item)
    return RawWageFixture(tuple(headed), tuple(written)), expected


def last_homes(bundle: Path) -> dict[str, dict[str, str]]:
    return {
        row["person_id"]: row
        for row in table(bundle / "residence.csv")
        if row["as_of_date"][:7] == LAST
    }


def moved_home(made: Window) -> tuple[str, str]:
    """One person and a cell of the catalogue that the generator did not give them."""
    homes = last_homes(made.bundles["residence.v1"])
    person = min(homes)
    (other,) = set(HOME_OF_CELL) - {homes[person]["residence_cell"]}
    return person, other


def invented_homes(made: Window, last_text: dict[str, str] | None = None):
    """The generated homes as source rows; one person moved in the last month."""
    chosen = last_text or {}
    moved, elsewhere = moved_home(made)
    rows = []
    for row in table(made.bundles["residence.v1"] / "residence.csv"):
        text, cell = HOME_TEXT, row["residence_cell"]
        if row["as_of_date"][:7] == LAST:
            text = chosen.get(row["person_id"], PLACEABLE)
            cell = elsewhere if row["person_id"] == moved else cell
        rows.append(
            RawResidence(
                row["person_id"],
                text,
                HOUSING[row["housing_class"]],
                cell,
                row["as_of_date"],
            )
        )
    return tuple(rows)


def _support(made: Window) -> dict:
    unread = made.root / "no-number-file"
    return dict(
        bundles=made.bundles,
        register_file=unread,
        fc_register_file=unread,
        cell_catalogue=made.root / "catalogue.csv",
        link_key=INVENTED_LINK_KEY,
        nationality_groups=NAT,
        reference_period=PERIOD,
    )


def job_request(made: Window, rows, folder: str = "swap") -> EmploymentSwapRequest:
    return EmploymentSwapRequest(
        raw_rows=rows,
        coverage=coverage_of(made.bundles["employment.v1"]),
        row_ceiling=len(rows),
        seed=JOB_SEED,
        marker=JOB_MARK,
        lineage=JOB_LINEAGE,
        output_dir=made.root / folder,
        link_output=made.root / f"{folder}-link",
        produced_at=PRODUCED_AT,
        dependencies=FeedDependencies(
            register_months=shown_owners(made), gender_status="not_drawn"
        ),
        **_support(made),
        work_parent=link_work(made.root / f"{folder}-link"),
    )


def pay_request(made: Window, raw: RawWageFixture, folder: str = "swap"):
    return WageSwapRequest(
        raw=raw,
        coverage=coverage_of(made.bundles["wages.v1"]),
        release_window=WINDOW[:-1],
        seed=PAY_SEED,
        marker=PAY_MARK,
        lineage=PAY_LINEAGE,
        file_ceiling=len(raw.salary_files),
        record_ceiling=len(raw.salary_records),
        output_dir=made.root / folder,
        register_months=shown_owners(made),
        link_output=made.root / f"{folder}-link",
        **_support(made),
        work_parent=link_work(made.root / f"{folder}-link"),
    )


def home_request(made: Window, rows, folder: str = "swap") -> SwapRequest:
    return SwapRequest(
        raw_rows=rows,
        seed=HOME_SEED,
        marker=default_marker(),
        lineage=default_lineage(),
        volume_envelope=len(rows),
        output_dir=made.root / folder,
        register_months=shown_owners(made),
        link_output=made.root / f"{folder}-link",
        **_support(made),
        work_parent=link_work(made.root / f"{folder}-link"),
    )


def run_swap(made: Window, feed: str):
    if feed == "employment":
        return inject_employment_swap(job_request(made, invented_jobs(made)))
    if feed == "wages":
        raw, _expected = invented_pay(made)
        return inject_wage_swap(pay_request(made, raw))
    return inject_residence_swap(home_request(made, invented_homes(made)))


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    made = generate(tmp_path_factory.mktemp("generated"), *invented_walk())
    assert set(made.verdicts.values()) == {"pass"}
    assert unlinked(linked(made)) == {}
    assert_whole_rows(made)
    return made


def test_t1_invented_jobs_of_the_last_month_pass_check_and_linkage(window, tmp_path):
    made = copy_case(window, tmp_path / "jobs")
    generated = [row for row in job_rows(made.root) if row["reference_month"] == LAST]
    rows = invented_jobs(made)
    last = [row for row in rows if row["reference_month"] == LAST]
    assert {(row["person_id"], row["establishment_id"]) for row in last} == {
        (row["person_id"], row["establishment_id"]) for row in generated
    }
    result = inject_employment_swap(job_request(made, rows))
    assert result.conformance.verdict == "pass"
    assert unlinked(result.linkage_report) == {}
    written = table(result.bundle / "employment_spell.csv")
    held = [row for row in written if row["reference_month"] == LAST]
    assert len(written) == len(rows)
    old = {(row["person_id"], row["establishment_id"]): row for row in generated}
    wanted = {(row["person_id"], row["establishment_id"]): row for row in last}
    assert len(held) == len(wanted) == len(old)
    for row in held:
        key = row["person_id"], row["establishment_id"]
        assert row["occupation_text"] == wanted[key]["occupation_text"]
        assert row["occupation_text"] != old[key]["occupation_text"]
        assert row["spell_start"] == wanted[key]["spell_start"]
        assert row["gender"] == ""


def test_t2_invented_pay_of_the_last_month_is_the_linked_pay(window, tmp_path):
    made = copy_case(window, tmp_path / "pay")
    generated = paid(made.root)
    raw, expected = invented_pay(made)
    result = inject_wage_swap(pay_request(made, raw))
    assert result.conformance.verdict == "pass"
    assert unlinked(result.linkage_report) == {}
    jobs = [
        row
        for row in table(result.link_output / "linked_job_month.csv")
        if row["month"] == LAST
    ]
    by_token = {
        (token("establishment", site), token("person", person)): (site, person, amounts)
        for (site, person), amounts in expected.items()
    }
    assert len(jobs) == len(expected)
    for row in jobs:
        site, person, amounts = by_token[
            row["establishment_token"], row["person_token"]
        ]
        for name in PAY:
            assert row[name] == amounts[name]
        old = generated[LAST, site, person]
        assert any(row[name] != old[name] for name in PAY)
    written = {
        (row["file_id"], row["person_id"]): row
        for row in table(result.bundle / "salary_record.csv")
    }
    for item in raw.salary_records:
        held = written[item["file_id"], item["person_id"]]
        assert held["payment_type"] == item["payment_type"]
        assert held["basic_salary"] == item["basic_salary"]
        assert held["net_salary"] == item["net_salary"]


def test_t3_invented_homes_of_the_last_month_keep_source_addresses_out(
    window, tmp_path
):
    made = copy_case(window, tmp_path / "homes")
    generated = last_homes(made.bundles["residence.v1"])
    people = sorted(generated)
    texts = {people[0]: PLACEABLE, people[1]: UNPLACEABLE, people[2]: AMBIGUOUS}
    handed = invented_homes(made, texts)
    result = inject_residence_swap(home_request(made, handed))
    assert result.feed_verdict == "pass"
    wanted = {row.person_id: row for row in handed if row.as_of_date[:7] == LAST}
    written = last_homes(result.bundle)
    assert sorted(written) == sorted(wanted) == people
    for person, row in written.items():
        assert row["residence_cell"] == wanted[person].region
        assert row["cell_status"] == "resolved"
        assert HOUSING[row["housing_class"]] == wanted[person].property_type
    moved, elsewhere = moved_home(made)
    lived = linked_cells(result.link_output)
    assert written[moved]["residence_cell"] == elsewhere
    assert lived[token("person", moved)] == elsewhere
    assert generated[moved]["residence_cell"] != elsewhere
    unmoved = [person for person in people if person != moved]
    for person in unmoved:
        assert written[person]["residence_cell"] == generated[person]["residence_cell"]
    blob = "".join(
        path.read_text(encoding="utf-8")
        for path in result.bundle.rglob("*")
        if path.is_file()
    ) + "".join(
        path.read_text(encoding="utf-8")
        for path in result.link_output.rglob("*")
        if path.is_file()
    )
    blob += result.adapter_manifest.read_text(encoding="utf-8")
    for text in (HOME_TEXT, PLACEABLE, UNPLACEABLE, AMBIGUOUS):
        assert text not in blob
    for person in people[:3]:
        assert lived[token("person", person)]
    other = copy_case(window, tmp_path / "unresolved")
    rows = tuple(
        replace(row, region="")
        if row.person_id == people[1] and row.as_of_date[:7] == LAST
        else row
        for row in invented_homes(other)
    )
    request = home_request(other, rows)
    expect_refusal(
        lambda: inject_residence_swap(request),
        "CELL_FORM",
        request.link_output,
    )


def linked_cells(folder: Path) -> dict[str, str]:
    return {
        row["person_token"]: row["residence_cell"]
        for row in table(folder / "linked_resident_month.csv")
        if row["month"] == LAST
    }


def address_homes(made: Window) -> tuple[tuple[RawAddressResidence, ...], AddressMap]:
    """The same homes handed as addresses, with one unknown and one ambiguous."""
    people = sorted(last_homes(made.bundles["residence.v1"]))
    fault = {people[1]: UNKNOWN_HOME, people[2]: TWO_CELL_HOME}
    rows = []
    for row in invented_homes(made):
        home = HOME_OF_CELL[row.region]
        if row.as_of_date[:7] == LAST:
            home = fault.get(row.person_id, home)
        rows.append(
            RawAddressResidence(row.person_id, *home, row.property_type, row.as_of_date)
        )
    table_rows = (
        *(AddressRow(*home, int(cell)) for cell, home in HOME_OF_CELL.items()),
        *(AddressRow(*TWO_CELL_HOME, int(cell)) for cell in HOME_OF_CELL),
    )
    return tuple(rows), _handed(EMPTY_MAP, table_rows)


def test_t3_homes_handed_as_addresses_get_the_cell_of_the_map_or_none(window, tmp_path):
    made = copy_case(window, tmp_path / "addresses")
    generated = last_homes(made.bundles["residence.v1"])
    rows, address_map = address_homes(made)
    result = inject_residence_swap(
        replace(home_request(made, rows), address_map=address_map)
    )
    assert result.feed_verdict == "pass"
    written = last_homes(result.bundle)
    lived = linked_cells(result.link_output)
    people = sorted(generated)
    moved, elsewhere = moved_home(made)
    assert sorted(written) == people
    for person in people:
        cell = generated[person]["residence_cell"]
        cell = elsewhere if person == moved else cell
        placed = person not in people[1:3]
        assert written[person]["residence_cell"] == (cell if placed else "")
        assert written[person]["cell_status"] == (
            "resolved" if placed else "unresolved"
        )
        assert written[person]["housing_class"] == generated[person]["housing_class"]
        assert lived[token("person", person)] == written[person]["residence_cell"]
    blob = b"".join(
        path.read_bytes()
        for folder in (result.bundle.parent, result.link_output)
        for path in folder.rglob("*")
        if path.is_file()
    )
    for home in (*HOME_OF_CELL.values(), UNKNOWN_HOME, TWO_CELL_HOME):
        assert not any(part.encode() in blob for part in home)


def _order(rows):
    return sorted(tuple(row[name] for name in sorted(row)) for row in rows)


def _same_except(before, after, columns: frozenset[str]) -> None:
    kept_before = [row for row in before if row["month"] != LAST]
    kept_after = [row for row in after if row["month"] != LAST]
    assert _order(kept_before) == _order(kept_after)
    keys = [name for name in before[0] if name not in columns]
    month_before = sorted(
        (row for row in before if row["month"] == LAST),
        key=lambda row: tuple(row[name] for name in keys),
    )
    month_after = sorted(
        (row for row in after if row["month"] == LAST),
        key=lambda row: tuple(row[name] for name in keys),
    )
    assert len(month_before) == len(month_after)
    for left, right in zip(month_before, month_after, strict=True):
        for name in left:
            if name not in columns:
                assert left[name] == right[name]


@pytest.mark.parametrize("feed", ["employment", "wages", "residence"])
def test_t4_the_two_feeds_not_exchanged_keep_their_bytes(window, tmp_path, feed):
    made = copy_case(window, tmp_path / feed)
    before = {name: tree_bytes(made.bundles[name]) for name in COMPANIONS[feed]}
    linked(made, "without")
    result = run_swap(made, feed)
    for name in COMPANIONS[feed]:
        assert tree_bytes(made.bundles[name]) == before[name]
    _same_except(
        table(made.root / "without/linked_job_month.csv"),
        table(result.link_output / "linked_job_month.csv"),
        JOB_COLS[feed],
    )
    _same_except(
        table(made.root / "without/linked_resident_month.csv"),
        table(result.link_output / "linked_resident_month.csv"),
        HOME_COLS[feed],
    )
    if feed == "residence":
        before_cells = linked_cells(made.root / "without")
        after_cells = linked_cells(result.link_output)
        moved, elsewhere = moved_home(made)
        assert after_cells == {**before_cells, token("person", moved): elsewhere}


def _swap_bytes(result) -> dict[str, bytes]:
    files = {"feed/" + n: p for n, p in tree_bytes(result.bundle).items()}
    files["adapter_manifest.json"] = result.adapter_manifest.read_bytes()
    files.update({"link/" + n: p for n, p in tree_bytes(result.link_output).items()})
    return files


@pytest.mark.parametrize("feed", ["employment", "wages", "residence"])
def test_t5_one_seed_repeats_the_feed_the_manifest_and_the_link(
    window, tmp_path, monkeypatch, feed
):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    runs = [
        _swap_bytes(run_swap(copy_case(window, tmp_path / name), feed))
        for name in ("first", "second", "elsewhere")
    ]
    assert runs[0] == runs[1] == runs[2]


def expect_refusal(call, reason: str, link: Path, *rules: str) -> SwapRefusal:
    with pytest.raises(SwapRefusal) as caught:
        call()
    assert caught.value.reason == reason
    for rule in rules:
        assert rule in caught.value.rule_ids
    assert not link.exists()
    return caught.value


def counted_in(file: dict[str, str], record: dict[str, str]) -> dict[str, str]:
    """The pay file as its header must read with one record more."""
    total = Decimal(file["total_salaries"]) + Decimal(record["net_salary"])
    return dict(
        file,
        record_count=str(int(file["record_count"]) + 1),
        total_salaries=f"{total:.2f}",
    )


def test_t6_a_person_in_no_generated_feed_is_held_as_the_door_answers(window, tmp_path):
    made = copy_case(window, tmp_path / "job-stranger")
    rows = list(invented_jobs(made))
    extra = dict(rows[-1], person_id=STRANGER)
    result = inject_employment_swap(job_request(made, tuple([*rows, extra])))
    assert unlinked(result.linkage_report)["SPELL_WITHOUT_WAGE"] == 1
    assert (result.link_output / "linked_job_month.csv").is_file()

    made = copy_case(window, tmp_path / "pay-stranger")
    raw, _expected = invented_pay(made)
    files = [dict(row) for row in raw.salary_files]
    records = [dict(row) for row in raw.salary_records]
    last_file = next(row for row in files if row["salary_month"] == LAST)
    stranger = dict(
        records[-1],
        person_id=STRANGER,
        file_id=last_file["file_id"],
        record_sequence=str(int(last_file["record_count"]) + 1),
    )
    last_file.update(counted_in(last_file, stranger))
    request = pay_request(made, RawWageFixture(tuple(files), (*records, stranger)))
    expect_refusal(
        lambda: inject_wage_swap(request), "LINKAGE_COVERAGE", request.link_output
    )

    made = copy_case(window, tmp_path / "home-stranger")
    homes = list(invented_homes(made))
    sample = homes[-1]
    homes.append(
        RawResidence(
            STRANGER, PLACEABLE, sample.property_type, sample.region, sample.as_of_date
        )
    )
    result = inject_residence_swap(home_request(made, tuple(homes)))
    assert result.feed_verdict == "pass"
    assert (result.link_output / "linked_resident_month.csv").is_file()
    tokens = {
        row["person_token"]
        for row in table(result.link_output / "linked_resident_month.csv")
    }
    assert token("person", STRANGER) not in tokens


def test_t6_a_second_row_for_one_person_and_month_refuses(window, tmp_path):
    made = copy_case(window, tmp_path / "job-dup")
    rows = list(invented_jobs(made))
    request = job_request(
        made, tuple([*rows, dict(rows[-1], occupation_text="invented second title")])
    )
    expect_refusal(
        lambda: inject_employment_swap(request), "KEY_NOT_UNIQUE", request.link_output
    )

    made = copy_case(window, tmp_path / "pay-dup")
    raw, _expected = invented_pay(made)
    last = raw.salary_records[-1]
    dup = dict(last, record_sequence=str(int(last["record_sequence"]) + 1))
    files = tuple(
        counted_in(row, dup) if row["file_id"] == dup["file_id"] else row
        for row in raw.salary_files
    )
    request = pay_request(made, RawWageFixture(files, (*raw.salary_records, dup)))
    refused = expect_refusal(
        lambda: inject_wage_swap(request), "FEED_REFUSED", request.link_output, "DAT-42"
    )
    assert set(refused.rule_ids) == {"DAT-42"}

    made = copy_case(window, tmp_path / "home-dup")
    homes = invented_homes(made)
    request = home_request(made, (*homes, homes[-1]))
    expect_refusal(
        lambda: inject_residence_swap(request), "KEY_NOT_UNIQUE", request.link_output
    )


def test_t6_a_pay_record_without_a_job_refuses(window, tmp_path):
    made = copy_case(window, tmp_path / "pay-nojob")
    raw, _expected = invented_pay(made)
    files = [dict(row) for row in raw.salary_files]
    records = [dict(row) for row in raw.salary_records]
    last_ids = {row["file_id"] for row in files if row["salary_month"] == LAST}
    for row in records:
        if row["file_id"] in last_ids:
            row["person_id"] = STRANGER
            break
    request = pay_request(made, RawWageFixture(tuple(files), tuple(records)))
    expect_refusal(
        lambda: inject_wage_swap(request), "LINKAGE_COVERAGE", request.link_output
    )


def test_t6_a_row_of_another_month_refuses(window, tmp_path):
    made = copy_case(window, tmp_path / "job-month")
    rows = list(invented_jobs(made))
    extra = dict(rows[-1], reference_month="2026-01", spell_start="2026-01-01")
    request = job_request(made, tuple([*rows, extra]))
    expect_refusal(
        lambda: inject_employment_swap(request),
        "FEED_REFUSED",
        request.link_output,
        "DAT-05",
    )

    made = copy_case(window, tmp_path / "pay-month")
    raw, _expected = invented_pay(made)
    files = [dict(row) for row in raw.salary_files]
    files[-1]["salary_month"] = "2026-01"
    request = pay_request(made, RawWageFixture(tuple(files), raw.salary_records))
    expect_refusal(
        lambda: inject_wage_swap(request), "FEED_REFUSED", request.link_output, "DAT-45"
    )

    made = copy_case(window, tmp_path / "home-month")
    homes = list(invented_homes(made))
    sample = homes[-1]
    homes.append(
        RawResidence(
            sample.person_id,
            PLACEABLE,
            sample.property_type,
            sample.region,
            "2026-01-31",
        )
    )
    request = home_request(made, tuple(homes))
    expect_refusal(
        lambda: inject_residence_swap(request),
        "FEED_REFUSED",
        request.link_output,
        "DAT-05",
    )


def test_t6_an_origin_other_than_synthetic_is_held_as_the_door_answers(
    window, tmp_path
):
    made = copy_case(window, tmp_path / "job-origin")
    request = replace(
        job_request(made, invented_jobs(made)),
        marker=OriginMarker("public", "employment_swap", "1"),
    )
    expect_refusal(
        lambda: inject_employment_swap(request), "ORIGIN_REJECTED", request.link_output
    )

    made = copy_case(window, tmp_path / "pay-origin")
    raw, _expected = invented_pay(made)
    request = replace(
        pay_request(made, raw), marker=OriginMarker("public", "wage_swap", "1")
    )
    expect_refusal(
        lambda: inject_wage_swap(request), "ORIGIN_REJECTED", request.link_output
    )

    made = copy_case(window, tmp_path / "home-origin")
    request = replace(
        home_request(made, invented_homes(made)),
        marker=OriginMarker("public", "residence_swap", "1"),
    )
    expect_refusal(
        lambda: inject_residence_swap(request), "ORIGIN_REJECTED", request.link_output
    )

    made = copy_case(window, tmp_path / "home-simulated")
    request = replace(
        home_request(made, invented_homes(made)),
        marker=OriginMarker("simulated", "residence_swap", "1"),
    )
    result = inject_residence_swap(request)
    assert result.feed_verdict == "pass"
    assert (result.link_output / "linked_resident_month.csv").is_file()
