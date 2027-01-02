"""S4-T15. The generated wage feed beside independent, invented salary rows.

Amounts are QAR per month. Establishments and groups exercise DAT-04 only.
They say nothing about the dated workplace still due under S4-T02.
"""

import json
from collections.abc import Iterable
from dataclasses import replace
from itertools import count, groupby
from operator import itemgetter
from pathlib import Path
from unittest.mock import Mock

import pytest
from builders import ident, person, write_bundle
from custodian.tests.worldgen import test_wage_feed as world
from custodian.tests.worldgen.test_wage_swap_plants import feed_reasons, refused
from employment_swap_fixture import assert_same_bytes, tree_bytes
from feed_builders import activity, establishment, legal_entity, residence_row
from hypothesis import example, given, settings
from hypothesis import strategies as st
from linkage_fixtures import (
    E_A,
    E_B,
    G_ONE,
    L_ONE,
    L_TWO,
    P_STAYER,
    REG_A,
    REG_B,
    link_work,
    salary_file,
    salary_record,
    shown_months,
    spell,
)
from wage_swap_fixture import assert_swap_invariants, base_request, comparison_view

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.conformance.schema_check import (
    header_names,
    load_schema,
    value_matches,
)
from eii_custodian.linkage import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.tokens import keyed_token
from eii_custodian.worldgen.adapters import wage_swap
from eii_custodian.worldgen.adapters.wage_swap import (
    RawWageFixture,
    WageSwapRequest,
    inject_wage_swap,
)
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages import feed
from eii_custodian.worldgen.wages.months import MonthRecord

PERIOD = "2024-01/2025-12"
MARCH = world.MARCH
G_TWO = ident("G", "AB7K2Q")
MARKS = {"origin": "synthetic", "generator_name": "worldgen", "generator_version": "va"}


def _request(
    root: Path,
    raw: RawWageFixture,
    companions: dict[str, Path],
    registers: tuple[RegisterMonth, ...] = world.REGISTERS,
) -> WageSwapRequest:
    """Declare the writer's window independently of its output."""
    coverage = {
        "contract": "wages.v1",
        "reference_period": PERIOD,
        "in_scope": feed.IN_SCOPE,
        "exclusions": [
            dict(code=code, description=text, estimated_share=None)
            for code, text in feed.EXCLUSIONS
        ],
        "exclusions_none_reason": None,
        "known_gaps": world.KNOWN_GAPS,
        "months": [
            dict(month=m, status="incomplete" if m == "2025-12" else "complete")
            for m in world.WINDOW
        ],
        **MARKS,
    }
    return replace(
        base_request(root),
        raw=raw,
        seed=world.SEED,
        reference_period=PERIOD,
        coverage=coverage,
        release_window=world.WINDOW[:-1],
        register_months=registers,
        bundles=companions,
        file_ceiling=67,
        record_ceiling=93,
    )


def _handed_world(root: Path) -> WageSwapRequest:
    """From employment alone. Two distinct rates make a misplaced payment visible."""
    companions = world.other_feeds(root / "monthly")
    spells = world.table(companions["employment.v1"], "employment_spell")
    keys = sorted(
        (row["reference_month"], row["establishment_id"], row["person_id"])
        for row in spells
    )
    ids = IdentifierSequence(world.SEED, "F")
    totals = {1: "6123.45", 2: "13246.90"}
    rates = {1: ("5000.00", "6123.45"), 2: ("6000.00", "7123.45")}
    files, records = [], []
    for (month, employer), group in groupby(keys, itemgetter(0, 1)):
        workers = list(group)
        file_id = ids.next()
        header = salary_file(
            1, employer, month, totals[len(workers)], str(len(workers))
        )
        files.append(dict(header, file_id=file_id))
        for sequence, (_, _, worker) in enumerate(workers, 1):
            basic, net = rates[sequence]
            row = salary_record(
                1, str(sequence), worker, net=net, basic=basic, extra="1123.45"
            )
            records.append(dict(row, file_id=file_id))
    return _request(root, RawWageFixture(tuple(files), tuple(records)), companions)


def _generated(
    root: Path, request: WageSwapRequest, months: Iterable[Iterable[MonthRecord]]
) -> LinkageReport:
    result = world.write(root, months, registers=request.register_months)
    assert result.report.verdict == "pass", result.report.text()
    return link(
        {**request.bundles, feed.CONTRACT: root / "feed"},
        request.register_months,
        request.link_key,
        root / "generated-link",
        request.nationality_groups,
        work_parent=link_work(root / "generated-link"),
    )


def _check_bundle(bundle: Path) -> dict:
    assert set(tree_bytes(bundle)) == {
        "salary_file.csv",
        "salary_record.csv",
        "coverage.json",
        "feed_manifest.json",
    }
    manifest = world.document(bundle, "feed_manifest.json")
    assert MARKS.items() <= manifest.items()
    assert manifest["adapter"] == "synthetic"
    assert manifest["seed"] == world.SEED
    for entry, name, expected in zip(
        manifest["tables"], world.TABLES, (67, 93), strict=True
    ):
        assert (entry["name"], entry["row_count"]) == (name, expected)
        assert MARKS.items() <= entry.items()
        schema = load_schema("wages.v1", name)
        assert tuple(world.header(bundle, name)) == header_names(schema)
        rows = world.table(bundle, name)
        assert len(rows) == expected
        for row in rows:
            assert MARKS.items() <= row.items()
            assert all(
                value_matches(spec, row[key])
                for key, spec in schema["properties"].items()
            )
    return manifest


def test_t1_generated_and_handed_wages_share_contract_and_linkage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _handed_world(tmp_path)
    assert feed.check_feed is wage_swap.check_feed is check_feed
    checked = Mock(wraps=check_feed)
    monkeypatch.setattr(feed, "check_feed", checked)
    monkeypatch.setattr(wage_swap, "check_feed", checked)
    assert wage_swap.link is link
    linked_swap = Mock(wraps=link)
    monkeypatch.setattr(wage_swap, "link", linked_swap)
    report = _generated(tmp_path, request, world.small_world())
    result = inject_wage_swap(request)
    # Both stages see one private bundle; only the finished files are published.
    generated_call, handed_call = checked.call_args_list
    assert generated_call.args[:2] == (tmp_path / "scratch", "wages.v1")
    private, contract = handed_call.args[:2]
    assert (contract, private.name) == ("wages.v1", "bundle")
    assert private.parent.parent == request.output_dir
    assert private != result.bundle
    (linked_call,) = linked_swap.call_args_list
    links = linked_call.args[3]
    assert links.parent == request.link_output
    assert linked_call.args == (
        {**request.bundles, feed.CONTRACT: private},
        request.register_months,
        request.link_key,
        links,
        request.nationality_groups,
    )
    assert not private.parent.exists()
    assert not links.exists()
    assert result.conformance.verdict == "pass"
    assert report.linked_job_months == report.linked_resident_months == 93
    assert not any(dict(report.unlinked).values())
    generated = tmp_path / "feed"
    left = _check_bundle(generated)
    right = _check_bundle(result.bundle)
    assert left.keys() == right.keys()
    for a, b in zip(left["tables"], right["tables"], strict=True):
        assert a.keys() == b.keys()
    adapter = json.loads(result.adapter_manifest.read_bytes())
    assert (
        adapter["origin"],
        adapter["generator_name"],
        adapter["generator_version"],
    ) == ("synthetic", "wage_swap", "1")
    assert adapter["feed_sha256"] == feed_sha256(result.bundle, "wages.v1")
    linked = tmp_path / "generated-link"
    original = {
        **{name: world.table(generated, name) for name in world.TABLES},
        "coverage": world.document(generated, "coverage.json"),
        "jobs": world.table(linked, "linked_job_month"),
        "residents": world.table(linked, "linked_resident_month"),
        "report": report,
    }
    swapped = comparison_view(result)
    assert_swap_invariants(original, swapped)
    assert original["coverage"] == request.coverage
    _assert_order_and_pay(request, original, swapped)


def _assert_order_and_pay(
    request: WageSwapRequest, original: dict, swapped: dict
) -> None:
    """The full world has exactly one group per worker and month."""
    months = {
        file["file_id"]: file["salary_month"] for file in request.raw.salary_files
    }
    net_by_worker = {
        (
            months[record["file_id"]],
            keyed_token(request.link_key, "person", record["person_id"]),
        ): record["net_salary"]
        for record in request.raw.salary_records
    }
    assert len(net_by_worker) == 93
    for table, keys in (
        (
            "salary_file",
            ("file_id", "employer_establishment_id", "salary_month", "record_count"),
        ),
        ("salary_record", ("file_id", "person_id", "record_sequence")),
        ("jobs", ("month", "person_token", "group_token", "establishment_token")),
        ("residents", ("month", "person_token", "group_token", "establishment_token")),
    ):
        for a, b in zip(original[table], swapped[table], strict=True):
            assert itemgetter(*keys)(a) == itemgetter(*keys)(b)
            if table == "salary_record":
                assert (
                    a["net_salary"]
                    != b["net_salary"]
                    == {"1": "6123.45", "2": "7123.45"}[b["record_sequence"]]
                )
            if table in ("jobs", "residents"):
                assert (
                    a["net_salary"]
                    != b["net_salary"]
                    == net_by_worker[b["month"], b["person_token"]]
                )


def _two_jobs(root: Path, case: str) -> WageSwapRequest:
    """Two separate legal entities. Link the groups explicitly for this one month."""
    same = case == "one-group"
    change = case == "change"
    day = world.month_end(MARCH)
    groups = (G_ONE, G_ONE if same else G_TWO)
    legal = [
        legal_entity(day, legal_entity_id=entity, group_id=group)
        for entity, group in zip((L_ONE, L_TWO), groups, strict=True)
    ]
    companies = [
        establishment(
            day, establishment_id=e, legal_entity_id=entity, registration_number=r
        )
        for e, entity, r in ((E_A, L_ONE, REG_A), (E_B, L_TWO, REG_B))
    ]
    rows = {
        "business_register.v1": {
            "legal_entity": legal,
            "establishment": companies,
            "establishment_activity": [
                activity(day, establishment_id=e) for e in (E_A, E_B)
            ],
        },
        "employment.v1": {
            "employment_spell": [
                spell(MARCH, P_STAYER, E_A, end="2024-03-15" if change else ""),
                spell(MARCH, P_STAYER, E_B, start="2024-03-16" if change else None),
            ]
        },
        "residence.v1": {"residence": [residence_row(day, person_id=P_STAYER)]},
    }
    bundles = {
        name: write_bundle(
            root / name, name, tables, reference_period="2024-03/2024-03"
        )
        for name, tables in rows.items()
    }
    members = ((E_A, E_B),) if same else ((E_A,), (E_B,))
    registers = shown_months(
        (MARCH,),
        legal=(),
        groups=frozenset(map(frozenset, members)),
        establishments=frozenset({E_A, E_B}),
    )
    return _request(root, _handed_pair(case), bundles, registers)


def _handed_pair(case: str) -> RawWageFixture:
    a = salary_record(
        1, "1", P_STAYER, days="15", basic="1900.00", net="1600.00", deductions="300.00"
    )
    a["deduction_reason_code"] = "01"
    b = salary_record(
        2, "1", P_STAYER, days="16", basic="1900.00", net="2400.00", extra="500.00"
    )
    if case == "tie":
        b = dict(a, file_id=b["file_id"], working_days="16")
    elif case == "change":
        # The earlier employer pays more despite the lower basic rate.
        a = salary_record(
            1, "1", P_STAYER, days="15", basic="1800.00", net="2500.00", extra="700.00"
        )
    files = (
        salary_file(1, E_A, MARCH, a["net_salary"], "1"),
        salary_file(2, E_B, MARCH, b["net_salary"], "1"),
    )
    return RawWageFixture(files, (a, b))


def _march_pair(root: Path, case: str) -> tuple[Path, Path]:
    request = _two_jobs(root, case)
    low = world.pay(
        basic="2000.00",
        net="1800.00",
        extra="0.00",
        overtime="0.00",
        hours="0.00",
        deductions="200.00",
        reason="01",
        days=15,
    )
    high = world.pay(
        basic="2000.00",
        net="2300.00",
        extra="300.00",
        overtime="0.00",
        hours="0.00",
        days=16,
    )
    first, second = low, high
    if case == "tie":
        second = replace(low, working_days=16)
    elif case == "change":
        first = replace(
            high,
            working_days=15,
            basic_salary="1900.00",
            net_salary="2600.00",
            extra_income="700.00",
        )
    records = (
        MonthRecord(E_A, P_STAYER, MARCH, first),
        MonthRecord(E_B, P_STAYER, MARCH, second),
    )
    report = _generated(root, request, world.one_month(records, MARCH))
    result = inject_wage_swap(request)
    assert result.linkage_report == report
    assert report.linked_job_months == (1 if case == "one-group" else 2)
    assert report.deduplicated_rows == (1 if case == "one-group" else 0)
    assert report.linked_resident_months == 1
    assert not any(dict(report.unlinked).values())
    return root / "generated-link", result.link_output


def test_t2_basic_and_net_survive_both_directions(tmp_path: Path) -> None:
    generated, handed = _march_pair(tmp_path, "two-groups")
    amounts = itemgetter("basic_salary", "net_salary")
    for bundle, linked, expected in (
        (
            tmp_path / "feed",
            generated,
            [("2000.00", "1800.00"), ("2000.00", "2300.00")],
        ),
        (
            tmp_path / "swap/bundle",
            handed,
            [("1900.00", "1600.00"), ("1900.00", "2400.00")],
        ),
    ):
        assert list(map(amounts, world.table(bundle, "salary_record"))) == expected
        assert sorted(map(amounts, world.table(linked, "linked_job_month"))) == expected


# The hand rows give group, establishment, basic rate, net amount and working days.
# On equal net, linkage/assemble.py:337-343 passes the group kind and ordinal to
# linkage/dedup.py:62. The lower normalised group ID (G_TWO) wins, even though
# the first spell and lower establishment ID belong to G_ONE.
TWO_GENERATED = [
    (G_ONE, E_A, "2000.00", "1800.00", "15"),
    (G_TWO, E_B, "2000.00", "2300.00", "16"),
]
TWO_HANDED = [
    (G_ONE, E_A, "1900.00", "1600.00", "15"),
    (G_TWO, E_B, "1900.00", "2400.00", "16"),
]


@pytest.mark.parametrize(
    "case,generated_jobs,handed_jobs,generated_home,handed_home",
    [
        (
            "one-group",
            [(G_ONE, E_B, "2000.00", "4100.00", "16")],
            [(G_ONE, E_B, "1900.00", "4000.00", "16")],
            (G_ONE, E_B, "4100.00"),
            (G_ONE, E_B, "4000.00"),
        ),
        (
            "two-groups",
            TWO_GENERATED,
            TWO_HANDED,
            (G_TWO, E_B, "2300.00"),
            (G_TWO, E_B, "2400.00"),
        ),
        (
            "tie",
            [TWO_GENERATED[0], (G_TWO, E_B, "2000.00", "1800.00", "16")],
            [TWO_HANDED[0], (G_TWO, E_B, "1900.00", "1600.00", "16")],
            (G_TWO, E_B, "1800.00"),
            (G_TWO, E_B, "1600.00"),
        ),
        (
            "change",
            [(G_ONE, E_A, "1900.00", "2600.00", "15"), TWO_GENERATED[1]],
            [(G_ONE, E_A, "1800.00", "2500.00", "15"), TWO_HANDED[1]],
            (G_ONE, E_A, "2600.00"),
            (G_ONE, E_A, "2500.00"),
        ),
    ],
    ids=["one-group", "two-groups", "tie", "change"],
)
def test_t3_employer_group_jobs_and_one_resident(
    tmp_path: Path, case: str, generated_jobs, handed_jobs, generated_home, handed_home
) -> None:
    first, second = _march_pair(tmp_path, case)
    labels = {
        keyed_token(world.INVENTED_LINK_KEY, kind, label): label
        for kind, values in (("group", (G_ONE, G_TWO)), ("establishment", (E_A, E_B)))
        for label in values
    }
    worker = keyed_token(world.INVENTED_LINK_KEY, "person", P_STAYER)
    for folder, jobs, home in (
        (first, generated_jobs, generated_home),
        (second, handed_jobs, handed_home),
    ):
        written = world.table(folder, "linked_job_month")
        (resident,) = world.table(folder, "linked_resident_month")
        for row in [*written, resident]:
            assert (row["person_token"], row["month"]) == (worker, MARCH)
        assert all(row["wage_status"] == "linked" for row in written)
        assert sorted(
            (
                labels[r["group_token"]],
                labels[r["establishment_token"]],
                r["basic_salary"],
                r["net_salary"],
                r["working_days"],
            )
            for r in written
        ) == sorted(jobs)
        assert (
            labels[resident["group_token"]],
            labels[resident["establishment_token"]],
            resident["net_salary"],
        ) == home


@pytest.mark.parametrize(
    "sequence,errors",
    [
        ("1", {"DUPLICATE_SEQUENCE", "DUPLICATE_PERSON_FILE", "QUARANTINE_THRESHOLD"}),
        ("2", {"DUPLICATE_PERSON_FILE", "QUARANTINE_THRESHOLD"}),
    ],
    ids=["same-record", "same-person"],
)
def test_t4_duplicate_in_one_file(
    tmp_path: Path, sequence: str, errors: set[str]
) -> None:
    # The writer assigns its own sequence. Neither identical nor changed pay
    # can give one person a second record in this employer's file.
    first = world.hand_records()[-1]
    second = first if sequence == "1" else replace(first, pay=world.pay(net="1005.00"))
    with pytest.raises(WorldRefusal, match=r"^WAGE_MONTH_REPEATED$"):
        world.write(tmp_path, world.one_month((first, second), MARCH))
    assert not (tmp_path / "feed").exists()

    request = base_request(tmp_path)
    (file,) = request.raw.salary_files
    (row,) = request.raw.salary_records
    # Both header controls are valid, so only the repeated keys can refuse.
    raw = RawWageFixture(
        (dict(file, record_count="2", total_salaries="9999.00"),),
        (row, dict(row, record_sequence=sequence)),
    )
    assert feed_reasons(replace(request, raw=raw)) == errors
    assert not request.link_output.exists()


def test_t4_duplicate_monthly_pay_across_files(tmp_path: Path) -> None:
    """Two monthly filings by one employer are not two biweekly instalments."""
    request = base_request(tmp_path)
    second = salary_file(2, E_A, "2026-01", "4999.50", "1")
    row = dict(request.raw.salary_records[0], file_id=second["file_id"])
    raw = RawWageFixture(
        (*request.raw.salary_files, second), (*request.raw.salary_records, row)
    )
    result = inject_wage_swap(replace(request, raw=raw))
    report = result.linkage_report
    assert result.conformance.verdict == "pass"
    assert report.combined_biweekly == 0
    assert report.linked_job_months == report.linked_resident_months == 1
    (job,) = world.table(result.link_output, "linked_job_month")
    (resident,) = world.table(result.link_output, "linked_resident_month")
    assert (
        job["wage_status"],
        job["basic_salary"],
        job["net_salary"],
        resident["net_salary"],
    ) == ("no_wage", "", "", "")
    assert {name: n for name, n in report.unlinked if n} == {
        "DUPLICATE_MONTH_WAGE": 2,
        "SPELL_WITHOUT_WAGE": 1,
    }


@pytest.mark.parametrize("worker", [world.P_PART, person(9)], ids=["outside", "absent"])
def test_t5_unmatched_pay_has_the_same_linkage_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker: str
) -> None:
    """P_PART's only spell ended in March. The other person has no spell at all."""
    month = "2025-04"
    raw = RawWageFixture(
        (salary_file(1, E_B, month, "3000.00", "1"),),
        (salary_record(1, "1", worker, extra="500.00"),),
    )
    request = _request(tmp_path, raw, world.other_feeds(tmp_path / "monthly"))
    record = MonthRecord(E_B, worker, month, world.pay(net="1005.00", days=20))
    report = _generated(tmp_path, request, world.one_month((record,), month))
    assert {name: n for name, n in report.unlinked if n} == {
        "WAGE_WITHOUT_SPELL": 1,
        "SPELL_WITHOUT_WAGE": 93,
    }
    assert report.linked_job_months == report.linked_resident_months == 93
    linked = tmp_path / "generated-link"
    assert {r["wage_status"] for r in world.table(linked, "linked_job_month")} == {
        "no_wage"
    }
    assert {r["net_salary"] for r in world.table(linked, "linked_resident_month")} == {
        ""
    }
    # The shared linker writes its report privately before the adapter refuses.
    # Keep those bytes in memory, for a refusal leaves no file behind.
    seen: list[dict[str, bytes]] = []

    def observed(*args, **named):
        answer = link(*args, **named)
        seen.append(tree_bytes(args[3]))
        return answer

    monkeypatch.setattr(wage_swap, "link", observed)
    refused(request, "LINKAGE_COVERAGE")
    (private,) = seen
    assert_same_bytes(tree_bytes(linked), private)
    assert not request.link_output.exists()
    assert not request.output_dir.exists()


def test_t7_order_does_not_change_linked_numbers(tmp_path: Path) -> None:
    """Draw indices only, keeping the fixture bytes out of failure reports."""
    root = tmp_path / "ordered"
    request = _handed_world(root)
    months = world.all_months()
    report = _generated(root, request, months)
    result = inject_wage_swap(request)
    assert report == result.linkage_report
    assert report.linked_job_months == report.linked_resident_months == 93
    generated = tree_bytes(root / "generated-link")
    handed = tree_bytes(result.link_output)

    # Keep the calendar fixed and permute records within each month independently.
    within = [range(len(rows)) for rows in months]
    files = range(len(request.raw.salary_files))
    records = range(len(request.raw.salary_records))
    runs = count()
    # A single inversion across the November/December boundary lost one wage
    # under an order-dependent linker. Retain that draw beside full reversal.
    boundary = list(records)
    boundary[88], boundary[89] = boundary[89], boundary[88]

    @settings(deadline=None)  # OI-409. Each draw writes and links two feeds.
    @given(
        st.tuples(*(st.permutations(indices) for indices in within)),
        st.permutations(files),
        st.permutations(records),
    )
    @example(
        tuple(list(reversed(indices)) for indices in within),
        list(reversed(files)),
        list(reversed(records)),
    )
    @example(tuple(map(list, within)), list(files), boundary)
    def compare(
        month_orders: tuple[list[int], ...],
        file_order: list[int],
        record_order: list[int],
    ) -> None:
        folder = tmp_path / f"permutation-{next(runs)}"
        shuffled = [
            tuple(rows[i] for i in indices)
            for rows, indices in zip(months, month_orders, strict=True)
        ]
        raw = RawWageFixture(
            tuple(request.raw.salary_files[i] for i in file_order),
            tuple(request.raw.salary_records[i] for i in record_order),
        )
        changed = replace(
            request, raw=raw, output_dir=folder / "swap", link_output=folder / "link"
        )
        linked = _generated(folder, changed, shuffled)
        swapped = inject_wage_swap(changed)
        assert linked == swapped.linkage_report == report
        assert_same_bytes(generated, tree_bytes(folder / "generated-link"))
        assert_same_bytes(handed, tree_bytes(swapped.link_output))

    compare()
