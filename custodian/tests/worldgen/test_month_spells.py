"""Monthly spell accounts, walks and register bounds on invented worlds."""

from __future__ import annotations

import hashlib
import random
import time
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import make_dataclass, replace
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import pytest
import yaml
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_worldgen_stock import (
    sidecar_before,
    stock_inputs,
    stock_record,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment import spells as spell_module
from eii_custodian.worldgen.employment.identifiers import ID_STREAMS, IdentifierSequence
from eii_custodian.worldgen.employment.inputs import (
    FlowRates,
    WorldRefusal,
    read_flow_rates,
)
from eii_custodian.worldgen.employment.spells import (
    SPELL_STREAMS,
    CompanyMonths,
    Flow,
    Spell,
    SpellWalk,
    check_spells,
    company_months,
    derive_spells,
    flow_table,
)
from eii_custodian.worldgen.employment.stock import StockResult, build_december_stock
from eii_custodian.worldgen.employment.streams import RNG_STREAMS
from eii_custodian.worldgen.register.reader import RegisterCompany

MANIFEST = Path("custodian/worldgen/calibration_manifest.yaml")
SEED = "SYN-spell-seed"
GROUPS = WorkerGroups(
    ("national", "international"),
    (Fraction(1, 2), Fraction(1, 2)),
    "a" * 64,
)
DEFAULT = FlowRates(Fraction(3, 200), Fraction(3, 200), Fraction(3, 10), "test")
VARIATIONS = (
    (
        "joiner-low",
        FlowRates(Fraction(1, 200), DEFAULT.leaver, DEFAULT.mover_share, "test"),
        1519,
    ),
    (
        "joiner-high",
        FlowRates(Fraction(3, 100), DEFAULT.leaver, DEFAULT.mover_share, "test"),
        849,
    ),
    (
        "leaver-low",
        FlowRates(DEFAULT.joiner, Fraction(1, 200), DEFAULT.mover_share, "test"),
        955,
    ),
    (
        "leaver-high",
        FlowRates(DEFAULT.joiner, Fraction(3, 100), DEFAULT.mover_share, "test"),
        1719,
    ),
)


def rates(
    joiner: str = "0.015", leaver: str = "0.015", mover: str = "0.30"
) -> FlowRates:
    return FlowRates(Fraction(joiner), Fraction(leaver), Fraction(mover), "test")


def world(
    size: int = 1200,
    *,
    late: int = 3,
    employers: int = 12,
    shared_legal: bool = False,
    seed: str = SEED,
):
    people = IdentifierSequence(seed, "P")
    establishments = IdentifierSequence(seed, "E")
    eids = [establishments.next() for _ in range(employers + 2)]
    rows = []
    ordinary = [
        eid for index, eid in enumerate(eids[:employers]) if index != 1 or not late
    ]
    for index in range(size):
        eid = eids[1] if index < late else ordinary[index % len(ordinary)]
        rows.append(
            {
                "person_id": people.next(),
                "registration_number": "SYN-REG-" + eid[-6:],
                "establishment_id": eid,
                "occupation_group": str((index // 7) % 4),
                "employer_sector": "private",
                "worksite_basis": "unknown",
                "gender": "",
                "nationality_group": GROUPS.keys[index % 2],
            }
        )
    december = StockResult(
        tuple(rows),
        (),
        {"continuation": {"P": people.state()}, "gender": {"status": "not_drawn"}},
    )
    companies = {}
    for index, eid in enumerate(eids):
        first = 18 if index == 1 and late else (None if index == 0 else 0)
        companies[eid] = CompanyMonths(
            "SYN-L-SHARED" if shared_legal else f"SYN-L-{index}",
            "A",
            first,
            None,
            "SYN-REG-" + eid[-6:],
        )
    return december, companies


def coverage(walk: SpellWalk) -> dict[int, list[Mapping[str, str]]]:
    result = {month: [] for month in range(1, 25)}
    for spell in walk.spells:
        for month in range(spell.first, (spell.last or 24) + 1):
            result[month].append(spell.row)
    return result


def transitions(walk: SpellWalk):
    by_person = defaultdict(list)
    for spell in walk.spells:
        by_person[spell.row["person_id"]].append(spell)
    result = []
    for person_spells in by_person.values():
        ordered = sorted(person_spells, key=lambda spell: spell.first)
        result.extend(pairwise(ordered))
    return result


def walk_for(size: int = 300, flow_rates: FlowRates = DEFAULT, seed: str = SEED):
    december, companies = world(size, seed=seed)
    return derive_spells(december, companies, flow_rates, GROUPS, seed=seed)


def assert_monthly_accounts(walk: SpellWalk) -> None:
    months = coverage(walk)
    flows = {flow.month: flow for flow in walk.flows}
    assert set(months) == set(flows)
    for month, rows in months.items():
        flow = flows[month]
        assert len(rows) == flow.stock
        assert len({row["person_id"] for row in rows}) == len(rows)
        if month > 1:
            assert sum(spell.first == month for spell in walk.spells) == flow.starts
        assert sum(spell.last == month for spell in walk.spells) == flow.ends
    assert Counter(earlier.last for earlier, _later in transitions(walk)) == Counter(
        {flow.month: flow.movers for flow in walk.flows if flow.movers}
    )
    by_person = defaultdict(list)
    for spell in walk.spells:
        by_person[spell.row["person_id"]].append(spell)
    for person_spells in by_person.values():
        ordered = sorted(person_spells, key=lambda spell: spell.first)
        for earlier, later in pairwise(ordered):
            assert later.first == (earlier.last or 24) + 1


def test_t1_rates_come_from_the_manifest(tmp_path: Path) -> None:
    raw = yaml.safe_load(MANIFEST.read_bytes())
    expected = {
        "wage.joiner_rate": ("0.015", ["0.005", "0.03"], ["0.005", "0.015", "0.03"]),
        "wage.leaver_rate": ("0.015", ["0.005", "0.03"], ["0.005", "0.015", "0.03"]),
        "wage.mover_share": ("0.30", ["0.10", "0.50"], ["0.10", "0.30", "0.50"]),
    }
    assert set(expected) <= raw.keys()
    for key, (value, bounds, sweep) in expected.items():
        assert raw[key]["status"] == "ASSUMED"
        assert raw[key]["value"] == value
        assert raw[key]["range"] == bounds
        assert raw[key]["sweep"] == sweep
    found = read_flow_rates(MANIFEST)
    assert (found.joiner, found.leaver, found.mover_share) == (
        Fraction(3, 200),
        Fraction(3, 200),
        Fraction(3, 10),
    )
    assert found.sha256
    for key in expected:
        changed = dict(raw)
        changed.pop(key)
        path = tmp_path / (key + ".yaml")
        path.write_text(yaml.safe_dump(changed))
        with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
            read_flow_rates(path)


@pytest.mark.parametrize("value", ["1.5", "-0.1", "x", "nan", None, "0.031", "0.004"])
def test_t1_a_rate_that_is_no_share_of_its_range_refuses(
    tmp_path: Path, value: str | None
) -> None:
    """An anchored entry has no range. An assumed one keeps inside its own."""
    raw = yaml.safe_load(MANIFEST.read_bytes())
    entry = raw["wage.leaver_rate"]
    if value in ("0.031", "0.004"):
        entry["value"] = value
        entry["sweep"].append(value)
    else:
        entry = {"status": "ANCHORED", "source_ids": ["invented"]}
        if value is not None:
            entry["value"] = value
    raw["wage.leaver_rate"] = entry
    assert _flow_code(tmp_path, raw) == "invalid_calibration"


def test_t1_a_rate_at_an_end_of_its_range_is_read(tmp_path: Path) -> None:
    raw = yaml.safe_load(MANIFEST.read_bytes())
    raw["wage.leaver_rate"]["value"] = "0.03"
    raw["wage.joiner_rate"]["value"] = "0.005"
    assert _flow_code(tmp_path, raw) == ""


def test_t1_another_wage_entry_is_left_to_its_reader(tmp_path: Path) -> None:
    raw = yaml.safe_load(MANIFEST.read_bytes())
    raw["wage.invented_entry"] = {"status": "ASSUMED"}
    assert _flow_code(tmp_path, raw) == ""


@pytest.mark.parametrize("first_is_missing", [True, False])
def test_t1_two_faults_end_in_the_code_of_the_first_key(
    tmp_path: Path, first_is_missing: bool
) -> None:
    raw = yaml.safe_load(MANIFEST.read_bytes())
    faults = ({"status": "ASSUMED"}, {"status": "invented"})
    first, last = faults if first_is_missing else faults[::-1]
    raw["wage.joiner_rate"], raw["wage.mover_share"] = first, last
    expected = "missing_calibration" if first_is_missing else "invalid_calibration"
    assert _flow_code(tmp_path, raw) == expected


def _flow_code(tmp_path: Path, raw: dict[str, object]) -> str:
    """The code that the reader of the flow rates ends in, or an empty text."""
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(raw))
    try:
        read_flow_rates(path)
    except Exception as error:
        return str(error) if isinstance(error, WorldRefusal) else type(error).__name__
    return ""


def test_t2_december_files_do_not_move(tmp_path: Path) -> None:
    expected = {
        "december_stock.csv": "f4a7b0d527bc75932d11d471a22230e8dc14f0d013201e364ba8633b6e61e4b1",
        "december_salary_targets.csv": "52f30e25a49435ed72f518922309d996c137eb56a8e5373f3e416cdb1f983c62",
        "december.json": "ad30ee159703e594c51c3026e04e0b6494f90af3f5e3aa886b79215e7fa36497",
    }
    out = tmp_path / "out"
    inputs = stock_inputs(tmp_path)
    december = build_december_stock(
        *inputs, seed="SYN-seed", destination=out, input_record=stock_record(inputs[1])
    )

    def digests():
        # Compare every pre-existing byte after projecting the one new field.
        import csv
        import io
        import json

        from eii_custodian.worldgen.employment.stock import _canonical

        stream = io.StringIO()
        with (out / "december_stock.csv").open(newline="") as handle:
            reader = csv.DictReader(handle)
            columns = [name for name in reader.fieldnames if name != "gender"]
            writer = csv.DictWriter(stream, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(
                {k: v for k, v in row.items() if k != "gender"} for row in reader
            )
        stock_bytes = stream.getvalue().encode()
        # The pin was taken while the file held the raw sums of the table: they
        # are laid back, so every other byte is still the pinned one.
        sidecar = json.loads(sidecar_before(out, inputs[1]))
        sidecar.pop("gender")
        sidecar["streams"].remove("gender")
        sidecar["tables"]["december_stock.csv"] = hashlib.sha256(
            stock_bytes
        ).hexdigest()
        sidecar.pop("sha256")

        # Check the new source metadata's lineage before the historical projection.
        manifest = yaml.safe_load(MANIFEST.read_bytes())
        keys = (
            "emp.dormant_share",
            "emp.financial_centre_jobs",
            "emp.pooled_spread",
            "emp.input_activity_mix",
        )
        declared = {key: manifest[key] for key in keys}
        current = json.dumps(declared, sort_keys=True, separators=(",", ":")).encode()
        assert (
            sidecar["input_hashes"]["manifest"] == hashlib.sha256(current).hexdigest()
        )
        historical = {
            key: {name: value for name, value in row.items() if name != "source_keys"}
            for key, row in declared.items()
        }
        before = json.dumps(historical, sort_keys=True, separators=(",", ":")).encode()
        assert hashlib.sha256(current).hexdigest() != hashlib.sha256(before).hexdigest()
        sidecar["input_hashes"]["manifest"] = hashlib.sha256(before).hexdigest()
        sidecar["sha256"] = hashlib.sha256(_canonical(sidecar)).hexdigest()
        return {
            "december_stock.csv": hashlib.sha256(stock_bytes).hexdigest(),
            "december_salary_targets.csv": hashlib.sha256(
                (out / "december_salary_targets.csv").read_bytes()
            ).hexdigest(),
            "december.json": hashlib.sha256(_canonical(sidecar)).hexdigest(),
        }

    assert digests() == expected
    assert set(SPELL_STREAMS).isdisjoint(RNG_STREAMS)
    register_keys = stock_register_keys(inputs[0], "SYN-seed")
    companies = {
        row["establishment_id"]: CompanyMonths(
            "SYN-L-" + row["establishment_id"],
            "A",
            None,
            None,
            register_keys[row["establishment_id"]],
        )
        for row in december.stock
    }
    if december.stock:
        derive_spells(december, companies, DEFAULT, GROUPS, seed="SYN-seed")
    assert digests() == expected


@settings(max_examples=8, deadline=None)
@example(0)
@example(250)
@example(300)
@given(st.integers(min_value=0, max_value=1200))
def test_t3_equal_rates_keep_the_size(size: int) -> None:
    table = flow_table(size, {}, DEFAULT)
    assert [flow.stock for flow in table.flows] == [size] * 24
    assert all(
        table.flows[month].starts == table.flows[month - 1].ends
        for month in range(1, 24)
    )
    assert table.added_in_december == 0
    if size == 300:
        assert (table.flows[1].starts, table.flows[0].ends, table.flows[0].movers) == (
            4,
            4,
            1,
        )
    if size == 250:
        assert table.flows[1].starts == 4


@settings(max_examples=6, deadline=None)
@example(1200, VARIATIONS[0])
@example(1200, VARIATIONS[1])
@example(1200, VARIATIONS[2])
@example(1200, VARIATIONS[3])
@given(st.integers(min_value=300, max_value=1200), st.sampled_from(VARIATIONS))
def test_t4_other_rates_follow_the_month_before(size: int, variation) -> None:
    _name, flow_rates, expected_january = variation
    table = flow_table(size, {18: 3}, flow_rates)
    assert len(table.flows) == 24
    flows = {flow.month: flow for flow in table.flows}
    for month in range(1, 24):
        previous = flows[max(month - 1, 1)].stock
        assert flows[month].ends == round(flow_rates.leaver * previous)
        expected_start = max(
            round(flow_rates.joiner * flows[month].stock), 3 if month + 1 == 18 else 0
        )
        if month < 23:
            assert flows[month + 1].starts == expected_start
        assert flows[month].movers == round(flow_rates.mover_share * flows[month].ends)
        assert (
            flows[month + 1].stock
            == flows[month].stock - flows[month].ends + flows[month + 1].starts
        )
    assert flows[24].stock == size
    if size == 1200:
        assert flows[1].stock == expected_january


def test_t5_openings_above_rate_are_kept() -> None:
    for openings, january, starts, excess in (
        (18, 1200, 18, 0),
        (19, 1199, 19, 1),
        (60, 1156, 60, 43),
    ):
        table = flow_table(1200, {18: openings}, DEFAULT)
        assert len(table.flows) == 24
        assert table.flows[0].stock == january
        assert table.flows[17].starts == starts
        assert table.starts_above_rate == (((18, excess),) if excess else ())


def test_t6_counts_that_cannot_be_met_refuse() -> None:
    with pytest.raises(WorldRefusal, match=r"^movers_above_joiners$"):
        flow_table(250, {}, rates(joiner="0.005"))
    assert flow_table(250, {}, DEFAULT).flows[1].starts == 4
    with pytest.raises(WorldRefusal, match=r"^january_size$"):
        flow_table(40, {2: 40}, DEFAULT)
    for leaver in ("1", "0.75"):
        with pytest.raises(WorldRefusal, match=r"^stock_below_zero$"):
            flow_table(100, {}, rates(joiner="0", leaver=leaver))


def test_t7_each_rate_moves_the_small_world() -> None:
    baseline = walk_for(1200)
    baseline_persons = {
        spell.row["person_id"] for spell in baseline.spells if spell.last is not None
    }
    variations = (
        *VARIATIONS,
        ("mover-low", rates(mover="0.10"), 1200),
        ("mover-high", rates(mover="0.50"), 1200),
    )
    for name, flow_rates, expected_january in variations:
        walk = walk_for(1200, flow_rates)
        assert walk.flows
        assert walk.flows[0].stock == expected_january, name
        assert_monthly_accounts(walk)
        expected_movers = (
            2 if name == "mover-low" else 9 if name == "mover-high" else None
        )
        if expected_movers is not None:
            assert walk.flows[0].movers == expected_movers
        persons = {
            spell.row["person_id"] for spell in walk.spells if spell.last is not None
        }
        assert persons != baseline_persons, name


def test_t8_december_is_the_stock() -> None:
    december, _companies = world()
    walk = walk_for(1200)
    assert getattr(walk, "january_start_unknown", False)
    open_rows = sorted(
        (spell.row for spell in walk.spells if spell.last is None),
        key=lambda row: row["person_id"],
    )
    assert open_rows == sorted(december.stock, key=lambda row: row["person_id"])


@settings(max_examples=3, deadline=None)
@given(st.integers(min_value=300, max_value=1200))
def test_t9_months_follow_the_counts(size: int) -> None:
    assert_monthly_accounts(walk_for(size))


@settings(max_examples=3, deadline=None)
@given(st.integers(min_value=300, max_value=1200))
def test_t10_a_mover_changes_employer(size: int) -> None:
    december, companies = world(size)
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    changed = transitions(walk)
    assert changed
    for earlier, later in changed:
        assert (
            companies[earlier.row["establishment_id"]].legal_entity
            != companies[later.row["establishment_id"]].legal_entity
        )
        assert earlier.row["person_id"] == later.row["person_id"]
        assert earlier.row["occupation_group"] == later.row["occupation_group"]
        assert earlier.row["nationality_group"] == later.row["nationality_group"]


def test_t11_companies_stand_in_their_own_months() -> None:
    december, companies = world()
    late_eid = next(eid for eid, company in companies.items() if company.first == 18)
    undated_eid = next(
        eid for eid, company in companies.items() if company.first is None
    )
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    months = coverage(walk)
    assert [
        sum(row["establishment_id"] == late_eid for row in months[month])
        for month in range(1, 25)
    ] == [0] * 17 + [3] * 7
    assert all(
        any(row["establishment_id"] == undated_eid for row in months[month])
        for month in range(1, 25)
    )
    assert walk.companies_without_date == 1


@settings(max_examples=4, deadline=None)
@example(300, DEFAULT)
@example(300, rates(joiner="0.03"))
@given(
    st.integers(min_value=300, max_value=1200),
    st.sampled_from((DEFAULT, rates(joiner="0.03"))),
)
def test_t12_no_draw_empties_a_company(size: int, flow_rates: FlowRates) -> None:
    december, companies = world(size)
    walk = derive_spells(december, companies, flow_rates, GROUPS, seed=SEED)
    staffed = {row["establishment_id"] for row in december.stock}
    months = coverage(walk)
    for eid in staffed:
        first = companies[eid].first
        for month in range(max(first or 1, 1), 25):
            assert any(row["establishment_id"] == eid for row in months[month])
    controlled_companies = {
        "SYN-E-A": CompanyMonths("SYN-L-A", "A", None, None, "SYN-REG-A"),
        "SYN-E-B": CompanyMonths("SYN-L-B", "A", None, None, "SYN-REG-B"),
    }
    current = [
        spell_module._Current(
            {
                "establishment_id": eid,
                "occupation_group": "1",
                "person_id": "SYN-P-" + eid[-1],
            },
            eid,
            None,
        )
        for eid in controlled_companies
    ]

    class Controlled:
        def sample(self, population, count):
            assert count == 2
            return [1, 0]

        def shuffle(self, values):
            return None

    assert (
        spell_module._draw_month(
            23,
            current,
            controlled_companies,
            Flow(23, 2, 0, 0, 1, 0),
            Flow(24, 2, 2, 0, 0, 0),
            Controlled(),
            Controlled(),
            Controlled(),
        )
        is None
    )


@settings(max_examples=3, deadline=None)
@given(st.integers(min_value=300, max_value=1200))
def test_t13_every_job_copies_a_december_job(size: int) -> None:
    december, companies = world(size)
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    places = {row["person_id"]: row for row in december.stock}
    assert walk.spells
    for spell in walk.spells:
        original = places[spell.place]
        assert original["establishment_id"] == spell.row["establishment_id"]
        assert original["occupation_group"] == spell.row["occupation_group"]
    empty = set(companies) - {row["establishment_id"] for row in december.stock}
    assert len(empty) == 2
    assert all(spell.row["establishment_id"] not in empty for spell in walk.spells)


def test_t14_new_persons_go_on_with_the_numbers() -> None:
    december, companies = world()
    initial = december.sidecar["continuation"]["P"]["counter"]
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    new = {spell.row["person_id"] for spell in walk.spells} - {
        row["person_id"] for row in december.stock
    }
    assert new
    assert walk.state["counter"] == initial + len(new)
    with pytest.raises(WorldRefusal, match=r"^invalid_continuation$"):
        derive_spells(december, companies, DEFAULT, GROUPS, seed="SYN-other-seed")


def test_t15_each_stream_moves_only_its_own_draws(monkeypatch) -> None:
    december, companies = world()
    first = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    assert first == derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    assert first.spells
    assert set(SPELL_STREAMS).isdisjoint(RNG_STREAMS)
    assert set(SPELL_STREAMS).isdisjoint(ID_STREAMS.values())
    original = spell_module.stream

    def changed(seed: str, name: str):
        return (
            random.Random(17) if name == "spell_nationality" else original(seed, name)
        )

    monkeypatch.setattr(spell_module, "stream", changed)
    second = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)

    def without_nationality(walk):
        return tuple(
            replace(spell, row={**spell.row, "nationality_group": ""})
            for spell in walk.spells
        )

    assert without_nationality(first) == without_nationality(second)
    assert any(
        a.row["nationality_group"] != b.row["nationality_group"]
        for a, b in zip(first.spells, second.spells, strict=True)
    )


def test_t16_walks_that_cannot_be_drawn_refuse() -> None:
    december, companies = world(300, late=0, employers=1)
    with pytest.raises(WorldRefusal, match=r"^month_unplaced$"):
        derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    december, companies = world()
    eid = next(iter(companies))
    closing = dict(companies)
    closing[eid] = replace(closing[eid], last=20)
    with pytest.raises(WorldRefusal, match=r"^closing_company$"):
        derive_spells(december, closing, DEFAULT, GROUPS, seed=SEED)
    redrawn = [
        walk_for(300, seed=f"SYN-seed-{index}").months_drawn_again
        for index in range(20)
    ]
    assert any(redrawn)


def test_t16_more_starts_than_jobs_cannot_be_drawn() -> None:
    december, companies = world(1500, late=0)
    with pytest.raises((WorldRefusal, ValueError)) as ended:
        derive_spells(december, companies, rates("0.999", "1", "0"), GROUPS, seed=SEED)
    assert repr(ended.value) == "WorldRefusal('month_unplaced')"


def test_t16_more_ends_than_lasting_jobs_cannot_be_drawn() -> None:
    december, companies = world(late=0)
    young = {eid: replace(company, first=6) for eid, company in companies.items()}
    with pytest.raises((WorldRefusal, ValueError)) as ended:
        derive_spells(december, young, rates("0", "0.1", "0"), GROUPS, seed=SEED)
    assert repr(ended.value) == "WorldRefusal('month_unplaced')"


def test_t17_the_bounds_refuse() -> None:
    december, companies = world(300)
    base = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    assert base.spells
    check_spells(base, december, companies)
    late_eid = next(eid for eid, company in companies.items() if company.first == 18)
    late_spell = next(
        spell
        for spell in base.spells
        if spell.row["establishment_id"] == late_eid and spell.first == 18
    )
    early = replace(
        base,
        spells=tuple(
            replace(spell, first=17) if spell == late_spell else spell
            for spell in base.spells
        ),
    )
    with pytest.raises(WorldRefusal, match=r"^spell_before_registration$"):
        check_spells(early, december, companies)
    cancelled = dict(companies)
    cancelled[late_eid] = replace(cancelled[late_eid], last=20)
    with pytest.raises(WorldRefusal, match=r"^spell_after_cancellation$"):
        check_spells(base, december, cancelled)

    def truncated(first: int | None = None, last: int | None = None):
        result = []
        for spell in base.spells:
            if spell.row["establishment_id"] != late_eid:
                result.append(spell)
                continue
            end = spell.last or 24
            new_first, new_last = max(spell.first, first or 1), min(end, last or 24)
            if new_first <= new_last:
                result.append(
                    replace(
                        spell,
                        first=new_first,
                        last=None if new_last == 24 else new_last,
                    )
                )
        return replace(base, spells=tuple(result))

    with pytest.raises(WorldRefusal, match=r"^generated_company_month$"):
        check_spells(truncated(first=20), december, companies)
    with pytest.raises(WorldRefusal, match=r"^generated_company_month$"):
        check_spells(truncated(last=22), december, companies)
    open_spell = next(spell for spell in base.spells if spell.last is None)
    changed = replace(
        base,
        spells=tuple(
            replace(spell, row={**spell.row, "nationality_group": "changed"})
            if spell == open_spell
            else spell
            for spell in base.spells
        ),
    )
    with pytest.raises(WorldRefusal, match=r"^december_moved$"):
        check_spells(changed, december, companies)


def test_t17_spells_that_leave_the_counts_refuse() -> None:
    """Each month's rows, starts, ends and movers are the counts of the walk."""
    december, companies = world(300)
    base = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    pairs = transitions(base)
    moved = {id(spell) for pair in pairs for spell in pair}
    alone = next(
        spell
        for spell in base.spells
        if spell.last is not None
        and spell.first < spell.last
        and id(spell) not in moved
    )
    earlier = next(pair[0] for pair in pairs)

    def code(spells: tuple[Spell, ...], flows: tuple[Flow, ...] = base.flows) -> str:
        try:
            check_spells(replace(base, spells=spells, flows=flows), december, companies)
        except WorldRefusal as error:
            return str(error)
        return ""

    def swapped(old: Spell, *new: Spell) -> tuple[Spell, ...]:
        kept = [spell for spell in base.spells if spell is not old]
        return (*kept, *new)

    assert alone.last is not None
    assert code(base.spells) == ""
    assert code(swapped(alone)) == "month_account"
    assert code(swapped(earlier)) == "month_account"
    halves = (replace(alone, last=alone.first), replace(alone, first=alone.first + 1))
    assert code(swapped(alone, *halves)) == "month_account"
    for field in ("stock", "starts", "ends", "movers"):
        flow = base.flows[5]
        changed = replace(flow, **{field: getattr(flow, field) + 1})
        flows = (*base.flows[:5], changed, *base.flows[6:])
        assert code(base.spells, flows) == "month_account", field
    assert code(base.spells, base.flows[:-1]) == "month_account"
    late = next(
        spell
        for spell in base.spells
        if spell.first > alone.last + 1
        and spell.last is None
        and id(spell) not in moved
    )
    waited = {**alone.row, "person_id": late.row["person_id"]}
    assert code(swapped(alone, replace(alone, row=waited))) == "person_months"


def test_t17_one_month_after_the_cancellation_is_too_late() -> None:
    december, companies = world(300)
    base = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    lasting = next(spell for spell in base.spells if spell.last is None)
    employer = lasting.row["establishment_id"]
    cancelled = {**companies, employer: replace(companies[employer], last=23)}
    with pytest.raises(WorldRefusal, match=r"^spell_after_cancellation$"):
        check_spells(base, december, cancelled)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("employer_sector", "other", "non_private_sector"),
        ("worksite_basis", "deployed_elsewhere", "worksite_basis"),
        ("extra", "invented", "stock_schema"),
    ],
)
def test_t18_rows_of_an_earlier_month_pass_the_stocks_own_check(
    field: str, value: str, reason: str
) -> None:
    december, companies = world(300)
    base = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    assert base.spells
    target = next(
        spell
        for spell in base.spells
        if spell.first <= 5 <= (spell.last or 24) and (spell.last or 24) < 24
    )
    changed = replace(
        base,
        spells=tuple(
            replace(spell, row={**spell.row, field: value})
            if spell == target
            else spell
            for spell in base.spells
        ),
    )
    with pytest.raises(WorldRefusal, match=f"^{reason}$"):
        check_spells(changed, december, companies)


def test_t19_a_companys_month_comes_from_the_register() -> None:
    rows = tuple(
        RegisterCompany(
            "biz_register",
            f"SYN-{index}",
            "Invented",
            "A",
            "A",
            None,
            True,
            f"SYN-{index}",
            registration_issue_date=day,
        )
        for index, day in enumerate(("2025-06-01", "2023-12-31", None), start=1)
    )
    registers = type("Registers", (), {"rows": rows})()
    identifiers = {
        f"biz_register:{row.key}": (f"SYN-E-{index}", f"SYN-L-{index}")
        for index, row in enumerate(rows, start=1)
    }
    found = company_months(registers, identifiers)
    assert [(company.first, company.last) for company in found.values()] == [
        (18, None),
        (0, None),
        (None, None),
    ]
    december = StockResult(
        (),
        (),
        {
            "continuation": {"P": IdentifierSequence(SEED, "P").state()},
            "gender": {"status": "not_drawn"},
        },
    )
    walk = derive_spells(december, found, DEFAULT, GROUPS, seed=SEED)
    assert walk.companies_without_date == 1


def test_t20_two_unlinked_registrations_are_two_employers() -> None:
    december, companies = world(300, late=0, employers=2)
    walk = derive_spells(december, companies, DEFAULT, GROUPS, seed=SEED)
    assert transitions(walk)
    shared = {
        eid: replace(company, legal_entity="SYN-L-SHARED")
        for eid, company in companies.items()
    }
    with pytest.raises(WorldRefusal, match=r"^month_unplaced$"):
        derive_spells(december, shared, DEFAULT, GROUPS, seed=SEED)


def test_t21_no_value_leaves() -> None:
    walk = walk_for(300)
    assert walk.spells
    assert not any(character.isdigit() for character in repr(walk))
    assert not any(character.isdigit() for character in str(walk))
    planted = make_dataclass("Planted", ["spells"])(walk.spells)
    assert any(character.isdigit() for character in repr(planted))
    for code in (
        "movers_above_joiners",
        "january_size",
        "month_unplaced",
        "closing_company",
        "spell_before_registration",
        "spell_after_cancellation",
        "generated_company_month",
        "december_moved",
        "month_account",
        "person_months",
        "stock_below_zero",
    ):
        assert str(WorldRefusal(code)) == code
        assert not any(character.isdigit() for character in repr(WorldRefusal(code)))


def _stationary_walk(december: StockResult) -> SpellWalk:
    return SpellWalk(
        tuple(Spell(row, row["person_id"], 1, None) for row in december.stock),
        flow_table(len(december.stock), {}, rates("0", "0", "0")).flows,
        {},
        0,
        0,
        (),
        0,
    )


def _refusal_code(operation) -> str:
    try:
        operation()
    except WorldRefusal as error:
        return str(error)
    except Exception as error:
        return type(error).__name__
    return ""


@pytest.mark.parametrize(
    "number,reason",
    [
        ("other", "registration_other_company"),
        ("SYN-REG-absent", "registration_unknown"),
    ],
)
@settings(max_examples=5, deadline=None)
@example(1)
@example(23)
@given(month=st.integers(min_value=1, max_value=23))
def test_keywalk_t1_earlier_month_uses_the_register(
    number: str, reason: str, month: int
) -> None:
    december, companies = world(2, late=0, employers=2)
    base = _stationary_walk(december)
    target, other = base.spells
    wrong = other.row["registration_number"] if number == "other" else number
    pieces = []
    if month > 1:
        pieces.append(replace(target, last=month - 1))
    planted = replace(
        target,
        row={**target.row, "registration_number": wrong},
        first=month,
        last=month,
    )
    pieces.append(replace(target, first=month + 1))
    flows = tuple(
        replace(
            flow,
            starts=int(flow.month in (month, month + 1) and flow.month > 1),
            ends=int(flow.month in (month - 1, month) and flow.month > 0),
            movers=int(flow.month in (month - 1, month) and flow.month > 0),
        )
        for flow in base.flows
    )
    changed = replace(base, spells=(*pieces, other, planted), flows=flows)
    assert coverage(changed)[24] == coverage(base)[24]
    assert _refusal_code(lambda: check_spells(changed, december, companies)) == reason


@pytest.mark.parametrize(
    "number,reason",
    [
        ("other", "registration_other_company"),
        ("SYN-REG-absent", "registration_unknown"),
    ],
)
@pytest.mark.parametrize("operation", ["check", "derive"])
def test_keywalk_t2_stock_cannot_witness_its_own_number(
    number: str, reason: str, operation: str
) -> None:
    december, companies = world(2, late=0, employers=2)
    first, other = december.stock
    wrong = other["registration_number"] if number == "other" else number
    changed = replace(december, stock=({**first, "registration_number": wrong}, other))
    walk = _stationary_walk(changed)
    assert coverage(walk)[24] == list(changed.stock)
    if operation == "check":
        observed = _refusal_code(lambda: check_spells(walk, changed, companies))
    else:
        observed = _refusal_code(
            lambda: derive_spells(
                changed, companies, rates("0", "0", "0"), GROUPS, seed=SEED
            )
        )
    assert observed == reason


def test_keywalk_t3_number_is_the_register_row_key() -> None:
    rows = (
        RegisterCompany(
            "biz_register",
            "SYN-REG-alpha",
            "Invented",
            "A",
            "A",
            None,
            True,
            "SYN-published-elsewhere",
        ),
        RegisterCompany(
            "biz_register",
            "SYN-REG-beta",
            "Invented",
            "B",
            "B",
            None,
            True,
            "SYN-REG-beta",
        ),
        RegisterCompany(
            "fc_register",
            "SYN-REG-gamma",
            "Invented",
            "C",
            "C",
            None,
            False,
            None,
        ),
    )
    identifiers = {
        "biz_register:SYN-REG-alpha": ("SYN-E-alpha", "SYN-L-alpha"),
        "biz_register:SYN-REG-beta": ("SYN-E-beta", "SYN-L-beta"),
        "fc_register:SYN-REG-gamma": ("SYN-E-gamma", "SYN-L-gamma"),
    }
    registers = type("Registers", (), {"rows": rows})()
    found = company_months(registers, identifiers)
    assert {
        eid: getattr(company, "registration_number", None)
        for eid, company in found.items()
    } == {
        "SYN-E-alpha": "SYN-REG-alpha",
        "SYN-E-beta": "SYN-REG-beta",
        "SYN-E-gamma": "SYN-REG-gamma",
    }


def test_keywalk_t4_unstaffed_company_changes_nothing() -> None:
    december, companies = world(2, late=0, employers=2)
    used = {row["establishment_id"] for row in december.stock}
    staffed = {eid: company for eid, company in companies.items() if eid in used}
    walk = _stationary_walk(december)
    assert _refusal_code(
        lambda: check_spells(walk, december, staffed)
    ) == _refusal_code(lambda: check_spells(walk, december, companies))


def test_keywalk_t4_unknown_establishment_keeps_its_outcome() -> None:
    december, companies = world(2, late=0, employers=2)
    missing = dict(companies)
    eid = december.stock[0]["establishment_id"]
    del missing[eid]
    with pytest.raises(KeyError) as error:
        check_spells(_stationary_walk(december), december, missing)
    assert error.value.args == (eid,)


def test_keywalk_empty_number_keeps_the_stock_refusal() -> None:
    december, companies = world(2, late=0, employers=2)
    first, other = december.stock
    eid = first["establishment_id"]
    # The company and job both have an empty number; agreement cannot admit it.
    row = RegisterCompany("biz_register", "", "Invented", "A", "A", None, True, None)
    registers = type("Registers", (), {"rows": (row,)})()
    changed_companies = {
        **companies,
        **company_months(
            registers, {"biz_register:": (eid, companies[eid].legal_entity)}
        ),
    }
    changed = replace(december, stock=({**first, "registration_number": ""}, other))
    assert (
        _refusal_code(
            lambda: check_spells(_stationary_walk(changed), changed, changed_companies)
        )
        == "stock_value"
    )


def test_keywalk_company_text_holds_no_values() -> None:
    _december, companies = world(2, late=0, employers=2)
    company = next(iter(companies.values()))
    assert repr(company) == "CompanyMonths()"
    assert str(company) == "CompanyMonths()"


# --- January search: independent month rule, never calls flow_table or _chain ---

SWEEP_JOINER = (Fraction(1, 200), Fraction(3, 200), Fraction(3, 100))
SWEEP_LEAVER = (Fraction(1, 200), Fraction(3, 200), Fraction(3, 100))
SWEEP_MOVER = (Fraction(1, 10), Fraction(3, 10), Fraction(1, 2))
MONTH_STEPS = 23
# Branch and bound on two million people stays well below this many month-rule runs:
# the proved January end is under four million, each split discards a range whose
# interval cannot beat the best December, and the remaining band is tens of January
# stocks, not millions.
MONTH_RULE_RUN_LIMIT = 20000
TWO_MILLION = 2000000
TEN_SECONDS = 10


def _independent_december(
    january: int, openings: Mapping[int, int], joiner: Fraction, leaver: Fraction
) -> int:
    """December stock of the month rule, written only for these tests."""
    stocks = [0] * 25
    stocks[1] = january
    for month in range(1, 24):
        previous = stocks[max(month - 1, 1)]
        ends = round(leaver * previous)
        starts = max(round(joiner * stocks[month]), openings.get(month + 1, 0))
        stocks[month + 1] = stocks[month] - ends + starts
        if stocks[month + 1] < 0:
            raise WorldRefusal("stock_below_zero")
    return stocks[24]


def _independent_choice(
    size: int,
    openings: Mapping[int, int],
    joiner: Fraction,
    leaver: Fraction,
    limit: int,
) -> tuple[int, int]:
    """Largest December not above size, then largest January, by full enumeration."""
    best_end = -1
    best_january = 0
    for january in range(0, limit + 1):
        ended = _independent_december(january, openings, joiner, leaver)
        if ended <= size and (
            ended > best_end or (ended == best_end and january > best_january)
        ):
            best_end = ended
            best_january = january
    return best_january, size - best_end


def _brief_january_limit(size: int, leaver: Fraction) -> int:
    """Largest January that the 23-month Fraction bound still admits."""
    bound = (Fraction(size) + Fraction(MONTH_STEPS, 2)) / (1 - MONTH_STEPS * leaver)
    return bound.numerator // bound.denominator


def _sweep_rates(rng: random.Random) -> FlowRates:
    return FlowRates(
        rng.choice(SWEEP_JOINER),
        rng.choice(SWEEP_LEAVER),
        rng.choice(SWEEP_MOVER),
        "test",
    )


def _drawn_openings(rng: random.Random) -> dict[int, int]:
    openings: dict[int, int] = {}
    for _ in range(rng.randint(0, 3)):
        openings[rng.randint(2, 24)] = rng.randint(0, 25)
    return openings


@pytest.mark.parametrize(
    "size,openings,joiner,leaver,january,added,neighbours",
    [
        (169, {23: 134}, "0.015", "0.015", 34, 0, ((32, 168), (33, 170), (35, 170))),
        (22, {}, "0.015", "0.03", 16, 6, ((15, 15), (17, 15), (18, 15))),
        (23, {}, "0.015", "0.03", 16, 7, ((15, 15), (17, 15), (18, 15))),
        (34, {12: 16}, "0.015", "0.02", 9, 9, ((8, 24), (10, 24), (11, 24))),
        (47, {}, "0.01", "0.015", 33, 14, ((32, 32), (34, 32), (35, 32))),
    ],
)
def test_january_t1_right_january_and_three_neighbours(
    size: int,
    openings: dict[int, int],
    joiner: str,
    leaver: str,
    january: int,
    added: int,
    neighbours: tuple[tuple[int, int], ...],
) -> None:
    flow_rates = rates(joiner, leaver)
    table = flow_table(size, openings, flow_rates)
    assert table.flows[0].stock == january
    assert table.added_in_december == added
    for neighbour, ended in neighbours:
        assert (
            _independent_december(
                neighbour, openings, flow_rates.joiner, flow_rates.leaver
            )
            == ended
        )


def test_january_t2_among_equals_the_largest_january() -> None:
    named = rates("0.03", "0.02")
    assert _independent_december(166, {}, named.joiner, named.leaver) == 206
    assert _independent_december(167, {}, named.joiner, named.leaver) == 206
    table = flow_table(206, {}, named)
    assert table.flows[0].stock == 167
    assert table.added_in_december == 0
    other = rates("0.005", "0.015", "0")
    assert _independent_december(98, {}, other.joiner, other.leaver) == 75
    assert _independent_december(100, {}, other.joiner, other.leaver) == 75
    chosen = flow_table(75, {}, other)
    assert chosen.flows[0].stock == 100
    assert chosen.added_in_december == 0


def test_january_t3_drawn_worlds_match_full_enumeration() -> None:
    named = (
        (169, {23: 134}, DEFAULT),
        (22, {}, rates("0.015", "0.03")),
        (47, {}, rates("0.01", "0.015")),
        (75, {}, rates("0.005", "0.015", "0")),
    )
    rng = random.Random(202612291)
    drawn = [
        (rng.randint(0, 400), _drawn_openings(rng), _sweep_rates(rng))
        for _ in range(48)
    ]
    for size, openings, flow_rates in (*named, *drawn):
        limit = _brief_january_limit(size, flow_rates.leaver)
        try:
            zero_end = _independent_december(
                0, openings, flow_rates.joiner, flow_rates.leaver
            )
        except WorldRefusal as error:
            with pytest.raises(WorldRefusal, match=rf"^{error}$"):
                flow_table(size, openings, flow_rates)
            continue
        if zero_end > size:
            with pytest.raises(WorldRefusal, match=r"^january_size$"):
                flow_table(size, openings, flow_rates)
            continue
        january, added = _independent_choice(
            size, openings, flow_rates.joiner, flow_rates.leaver, limit
        )
        try:
            table = flow_table(size, openings, flow_rates)
        except WorldRefusal as error:
            assert str(error) == "movers_above_joiners"
            continue
        assert table.flows[0].stock == january
        assert table.added_in_december == added


def test_january_t4_nothing_between_the_bound_and_twice_the_bound_fits() -> None:
    rng = random.Random(202612301)
    for _ in range(24):
        size = rng.randint(0, 400)
        openings = _drawn_openings(rng)
        flow_rates = _sweep_rates(rng)
        bound = (Fraction(size) + Fraction(MONTH_STEPS, 2)) / (
            1 - MONTH_STEPS * flow_rates.leaver
        )
        limit = bound.numerator // bound.denominator
        assert spell_module._january_search_limit(size, flow_rates.leaver) == limit
        twice = (2 * bound).numerator // (2 * bound).denominator
        for january in range(limit + 1, twice + 1):
            ended = _independent_december(
                january, openings, flow_rates.joiner, flow_rates.leaver
            )
            assert ended > size
        try:
            table = flow_table(size, openings, flow_rates)
        except WorldRefusal as error:
            assert str(error) in {"movers_above_joiners", "january_size"}
            continue
        assert table.flows[0].stock <= limit


def test_january_t5_refusals_of_today_and_twenty_three_leavers() -> None:
    with pytest.raises(WorldRefusal, match=r"^movers_above_joiners$"):
        flow_table(250, {}, rates(joiner="0.005"))
    with pytest.raises(WorldRefusal, match=r"^january_size$"):
        flow_table(40, {2: 40}, DEFAULT)
    for leaver in ("1", "0.75"):
        with pytest.raises(WorldRefusal, match=r"^stock_below_zero$"):
            flow_table(100, {}, rates(joiner="0", leaver=leaver))
    high = FlowRates(Fraction(1, 20), Fraction(1, 23), Fraction(0), "test")
    assert MONTH_STEPS * high.leaver == 1
    table = flow_table(100, {}, high)
    january, added = _independent_choice(100, {}, high.joiner, high.leaver, 400)
    assert table.flows[0].stock == january
    assert table.added_in_december == added
    over = FlowRates(Fraction(3, 200), Fraction(1, 10), Fraction(0), "test")
    assert MONTH_STEPS * over.leaver > 1
    moved = flow_table(100, {}, over)
    january, added = _independent_choice(100, {}, over.joiner, over.leaver, 2000)
    assert moved.flows[0].stock == january
    assert moved.added_in_december == added
    assert january == 997
    assert added == 0


def test_january_t6_two_million_people_within_ten_seconds(monkeypatch) -> None:
    runs = {"n": 0}
    original = spell_module._chain

    def counted(january, openings, flow_rates):
        runs["n"] += 1
        return original(january, openings, flow_rates)

    monkeypatch.setattr(spell_module, "_chain", counted)
    started = time.perf_counter()
    table = flow_table(TWO_MILLION, {}, DEFAULT)
    elapsed = time.perf_counter() - started
    assert elapsed < TEN_SECONDS
    assert 1 <= runs["n"] < MONTH_RULE_RUN_LIMIT
    assert table.flows[0].stock == TWO_MILLION
    assert table.added_in_december == 0
    assert table.flows[23].stock == TWO_MILLION


def test_january_t7_walk_closes_when_january_moved() -> None:
    flow_rates = rates("0.005", "0.015", "0")
    december, companies = world(75, late=0, employers=8)
    walk = derive_spells(december, companies, flow_rates, GROUPS, seed=SEED)
    assert walk.flows[0].stock == 100
    assert walk.added_in_december == 0
    assert_monthly_accounts(walk)
    check_spells(walk, december, companies)
    months = coverage(walk)
    assert len(months[1]) == 100
    assert len(months[24]) == 75
    assert len({spell.row["person_id"] for spell in walk.spells}) >= 75
    assert walk.spells
