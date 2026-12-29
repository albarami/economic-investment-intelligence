"""SYN-29: each realism key stands in the manifest, is read, and moves its own count."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_wage_feed import DECEMBER, WINDOW, table, write
from custodian.tests.worldgen.test_wage_month_parts import (
    DAYS,
    HOUSING_OWN,
    invented_rates,
    pay,
)
from custodian.tests.worldgen.test_wage_spell_levels import (
    HEAP_AMOUNT,
    HEAP_BELOW,
    levels_of,
    world,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.worldgen.employment.constants import (
    WAGE_HEAP_AMOUNT,
    WAGE_HEAP_BELOW,
)
from eii_custodian.worldgen.employment.inputs import (
    FlowRates,
    WorldRefusal,
    read_flow_rates,
)
from eii_custodian.worldgen.employment.spells import flow_table
from eii_custodian.worldgen.wages.months import MonthRecord
from eii_custodian.worldgen.wages.rates import read_wage_realism_rates
from eii_custodian.worldgen.wages.spell_levels import LevelRates

ROOT = repository_root(Path(__file__))
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
READER = ROOT / "custodian/src/eii_custodian/worldgen/wages/rates.py"
SIX = (
    "wage.employer_effect_sigma",
    "wage.flat_scale_share",
    "wage.heap_at_minimum",
    "wage.zero_pay_rate",
    "wage.late_filing_rate",
    "wage.nominal_drift",
)
MONTHLY = "the monthly wage numbers wait for proposed decision 0242"
MEAN = "a public mean, published or derived, that no rate reader takes from here"
UNREAD = "not read by the wage generator (decision 0051)"
# Each key that document 05 names and the manifest does not carry yet, with why.
NOT_CARRIED = {
    "wage.minimum_housing_allowance": MONTHLY,
    "wage.minimum_food_allowance": MONTHLY,
    "wage.heap_below": MONTHLY,
    "wage.deduction_share_of_basic": MONTHLY,
    "wage.deduction_reason_code": MONTHLY,
    "wage.overtime_monthly_hours": MONTHLY,
    "wage.overtime_premium": MONTHLY,
    "wage.overtime_incidence": MONTHLY,
    "wage.overtime_share_of_basic": MONTHLY,
    "wage.deduction_incidence": MONTHLY,
    "wage.mean_by_occupation": MEAN,
    "wage.private_sector_mean": MEAN,
    "wage.restaurant_annual": MEAN,
    "wage.within_cell_sigma": UNREAD,
    "wage.allowance_ratio": UNREAD,
}
TABLE_HEADING = "### 3.1 Starting table"
WAGE_KEY = re.compile(r"[`*_\s]*(wage\.[\w.]+)[`*_\s]*$")
CELL = re.compile(
    r"^(?P<value>\S+) \((?P<low>\S+) to (?P<high>\S+); sweep (?P<sweep>\S+)\)"
)
SEED = "SYN-wage-realism"
ZERO_NET = "0.00"
DELAYED = "delayed"
LATE_EMPLOYERS = 80
HEAP_PEOPLE = 40
ZERO_PEOPLE = 80
FLAT_EMPLOYERS = 40
FLOW_SIZE = 300


def _eid(index: int) -> str:
    return f"SYN-E-RA{index:04d}"


def _pid(index: int) -> str:
    return f"SYN-P-AA{index:04d}ZZ"


def _share_text(token: str, percent: bool) -> str:
    raw = token[:-1] if token.endswith("%") else token
    number = Fraction(raw) / 100 if percent else Fraction(raw)
    text = format(number, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def wage_lines(text: str) -> dict[str, list[str]]:
    """The wage rows of the table of section 3.1; one that stands elsewhere refuses."""
    lines = text.splitlines()
    assert lines.count(TABLE_HEADING) == 1, "heading of the table"
    head = lines.index(TABLE_HEADING)
    while not lines[head].startswith("| Key |"):
        head += 1
        assert not lines[head].startswith("#"), "head of the table"
    end = next((n for n in range(head, len(lines)) if not lines[n].strip()), len(lines))
    found: dict[str, list[str]] = {}
    for number, line in enumerate(lines):
        # A row is known by its first cell, however it is spaced or framed.
        row = line.strip().removeprefix("|").removesuffix("|")
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", row)]
        named = WAGE_KEY.match(cells[0])
        if len(cells) == 1 or named is None:
            continue
        key = named[1]
        assert head < number < end, f"row outside the table {key}"
        assert len(cells) == 4, f"form of the row {key}"
        assert key not in found, f"doubled row {key}"
        found[key] = cells
    return found


def check_inventory(text: str, raw: dict) -> None:
    """The document and the manifest name the same wage keys, less a closed list."""
    documented = set(wage_lines(text))
    carried = {key for key in raw if str(key).startswith("wage.")}
    assert carried <= documented, f"no row for {sorted(carried - documented)}"
    waiting = documented - carried
    assert waiting == set(NOT_CARRIED), (
        f"keys changed: {sorted(waiting ^ set(NOT_CARRIED))}"
    )


def document_rows(
    text: str | None = None,
) -> dict[str, tuple[str, list[str], list[str]]]:
    found: dict[str, tuple[str, list[str], list[str]]] = {}
    body = DOCUMENT.read_text(encoding="utf-8") if text is None else text
    for key, cells in wage_lines(body).items():
        if key not in SIX:
            continue
        assert cells[1] == "ASSUMED", key
        match = CELL.match(cells[2]) or CELL.search(cells[2])
        assert match, key
        percent = "%" in match["value"] or "%" in match["low"]
        found[key] = (
            _share_text(match["value"], percent),
            [_share_text(match["low"], percent), _share_text(match["high"], percent)],
            [_share_text(part, percent) for part in match["sweep"].split("/")],
        )
    return found


def write_manifest(path: Path, raw: dict) -> Path:
    path.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    return path


def loaded() -> dict:
    return yaml.safe_load(MANIFEST.read_bytes())


def with_value(tmp_path: Path, key: str, value: str) -> Path:
    raw = loaded()
    raw[key]["value"] = value
    return write_manifest(tmp_path / f"{key}-{value}.yaml", raw)


def sweep_of(key: str) -> list[str]:
    raw = loaded()
    assert key in raw
    return list(raw[key]["sweep"])


def realism_at(tmp_path: Path, key: str, value: str):
    return read_wage_realism_rates(with_value(tmp_path, key, value))


def flow_at(tmp_path: Path, key: str, value: str) -> FlowRates:
    read_wage_realism_rates(MANIFEST)
    return read_flow_rates(with_value(tmp_path, key, value))


def _moved(counts: list) -> None:
    assert counts[0] < counts[1] < counts[2]
    assert counts[2] - counts[0] == (counts[2] - counts[1]) + (counts[1] - counts[0])


def _check_rows(text: str | None = None) -> None:
    rows = document_rows(text)
    assert set(rows) == set(SIX)
    raw = loaded()
    for key, (value, bounds, sweep) in rows.items():
        assert key in raw
        entry = raw[key]
        assert entry["status"] == "ASSUMED"
        assert Fraction(str(entry["value"])) == Fraction(value)
        assert [Fraction(str(item)) for item in entry["range"]] == [
            Fraction(item) for item in bounds
        ]
        assert [Fraction(str(item)) for item in entry["sweep"]] == [
            Fraction(item) for item in sweep
        ]


def test_t1_six_entries_match_document_05() -> None:
    _check_rows()


def test_t1_every_wage_key_of_the_document_is_accounted_for() -> None:
    text, raw = DOCUMENT.read_text(encoding="utf-8"), loaded()
    check_inventory(text, raw)
    row = next(line for line in text.splitlines() if "`wage.zero_pay_rate` |" in line)
    more = text.replace(row, row + "\n" + row.replace("zero_pay_rate", "invented"))
    with pytest.raises(AssertionError, match=r"keys changed: \['wage\.invented'\]"):
        check_inventory(more, raw)
    with pytest.raises(AssertionError, match=r"no row for .*zero_pay_rate"):
        check_inventory(text.replace(row + "\n", ""), raw)
    later = text.replace(row, row + "\n" + row.replace("1% (", "2% ("))
    with pytest.raises(AssertionError, match=r"doubled row wage\.zero_pay_rate"):
        check_inventory(later, raw)
    with pytest.raises(AssertionError, match=r"keys changed: \['wage\.heap_below'\]"):
        check_inventory(text, {**raw, "wage.heap_below": raw["wage.zero_pay_rate"]})
    with pytest.raises(AssertionError):
        _check_rows(text.replace(row, row.replace("sweep 0.2/1/3", "sweep 0.2/1/2")))
    assert document_rows(text.replace(row, row.replace("ASSUMED", " ASSUMED ")))
    with pytest.raises(AssertionError, match=r"wage\.zero_pay_rate"):
        document_rows(text.replace(row, row.replace("ASSUMED", "ANCHORED")))


@pytest.mark.parametrize("frame", ["|{}", "|  {}", "|\t{}", "  | {}", "{}", "| **{}**"])
def test_t1_a_row_is_seen_however_it_is_spaced(frame: str) -> None:
    text, raw = DOCUMENT.read_text(encoding="utf-8"), loaded()
    row = next(line for line in text.splitlines() if "`wage.zero_pay_rate` |" in line)
    mark = "`wage.zero_pay_rate`"
    again = frame.format(mark) + row.split(mark, 1)[1]
    with pytest.raises(AssertionError, match=r"doubled row wage\.zero_pay_rate"):
        check_inventory(text.replace(row, row + "\n" + again), raw)
    more = again.replace("zero_pay_rate", "invented")
    with pytest.raises(AssertionError, match=r"keys changed: \['wage\.invented'\]"):
        check_inventory(text.replace(row, row + "\n" + more), raw)


@pytest.mark.parametrize("taken_out", [True, False])
@pytest.mark.parametrize("place", ["fence", "section", "before"])
def test_t1_a_row_that_stands_outside_the_table_refuses(
    place: str, taken_out: bool
) -> None:
    text, raw = DOCUMENT.read_text(encoding="utf-8"), loaded()
    row = next(line for line in text.splitlines() if "`wage.zero_pay_rate` |" in line)
    left = text.replace(row + "\n", "") if taken_out else text
    moved = {
        "fence": f"{left}\n```text\n{row}\n```\n",
        "section": left.replace("\n## 4. The frame\n", f"\n{row}\n\n## 4. The frame\n"),
        "before": left.replace(TABLE_HEADING, f"{row}\n\n{TABLE_HEADING}"),
    }[place]
    assert moved.count(row) == (1 if taken_out else 2)
    with pytest.raises(AssertionError, match=r"outside the table wage\.zero_pay_rate"):
        check_inventory(moved, raw)


def test_t1_a_bar_written_inside_a_cell_opens_no_new_cell() -> None:
    text, raw = DOCUMENT.read_text(encoding="utf-8"), loaded()
    row = next(line for line in text.splitlines() if "`wage.zero_pay_rate` |" in line)
    check_inventory(text.replace(row, row.replace("not published", r"no \| one")), raw)
    with pytest.raises(AssertionError, match=r"form of the row wage\.zero_pay_rate"):
        check_inventory(
            text.replace(row, row.replace("not published", "no | one")), raw
        )


def _entry_with(tmp_path: Path, key: str, place: str, text: str) -> Path:
    """The manifest with one number of one entry written as this YAML text."""
    raw = loaded()
    held = str(raw[key]["value"])
    mark = "THE-NUMBER"
    if place == "value":
        raw[key]["value"] = mark
    elif place == "sweep":
        raw[key]["sweep"] = [mark if str(x) == held else x for x in raw[key]["sweep"]]
    else:
        raw[key][place][-1] = mark
    body = yaml.safe_dump(raw, sort_keys=False)
    assert body.count(mark) == 1
    path = tmp_path / f"{key}-{place}.yaml"
    path.write_text(body.replace(mark, text), encoding="utf-8")
    return path


@pytest.mark.parametrize("place", ["value", "range", "sweep"])
@pytest.mark.parametrize("key", SIX)
def test_t2_a_number_without_quotes_refuses(
    tmp_path: Path, key: str, place: str
) -> None:
    entry = loaded()[key]
    held = str(entry["range"][-1] if place == "range" else entry["value"])
    exact = read_wage_realism_rates(MANIFEST).sha256
    quoted = _entry_with(tmp_path, key, place, f"'{held}'")
    assert read_wage_realism_rates(quoted).sha256 == exact
    decimal = held if "." in held else held + ".0"
    for text in (decimal, "true"):
        with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
            read_wage_realism_rates(_entry_with(tmp_path, key, place, text))


def test_t2_twenty_places_stay_or_refuse(tmp_path: Path) -> None:
    key, long = "wage.zero_pay_rate", "0.01000000000000000001"
    raw = loaded()
    raw[key]["value"] = long
    raw[key]["sweep"].append(long)
    path = write_manifest(tmp_path / "long.yaml", raw)
    assert read_wage_realism_rates(path).zero_pay_rate == Fraction(long)
    assert Fraction(long) != Fraction(str(float(long)))
    path.write_text(path.read_text().replace(f"'{long}'", long), encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(path)


def _drift(tmp_path: Path, name: str, value, first, swept, middle=None) -> Path:
    raw = loaded()
    entry = raw["wage.nominal_drift"]
    entry["value"] = value
    entry["range"][0] = first
    entry["sweep"][0] = swept
    if middle is not None:
        entry["sweep"].insert(1, middle)
    return write_manifest(tmp_path / f"{name}.yaml", raw)


def test_t2_a_whole_number_without_quotes_is_exact(tmp_path: Path) -> None:
    found = read_wage_realism_rates(_drift(tmp_path, "whole", 0, 0, 0))
    assert found.level.nominal_drift == 0


@pytest.mark.parametrize(
    ("value", "first", "swept", "middle"),
    [
        (0.0, 0, 0, None),
        (0, 0.0, 0, None),
        (0, 0, 0, 0.005),
        (False, 0, 0, None),
        (0, 0, 0, True),
    ],
    ids=["value", "range", "sweep", "truth-value", "swept-truth-value"],
)
def test_t2_one_loose_number_refuses_in_each_place(
    tmp_path: Path, value, first, swept, middle
) -> None:
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(_drift(tmp_path, "loose", value, first, swept, middle))


@pytest.mark.parametrize("key", SIX)
def test_t2_an_entry_without_any_quotes_refuses(tmp_path: Path, key: str) -> None:
    raw = loaded()
    entry = raw[key]
    entry["value"] = float(entry["value"])
    entry["range"] = [float(number) for number in entry["range"]]
    entry["sweep"] = [float(number) for number in entry["sweep"]]
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(write_manifest(tmp_path / "loose.yaml", raw))


@pytest.mark.parametrize(
    ("key", "value", "bounds"),
    [
        ("wage.zero_pay_rate", "often", None),
        ("wage.employer_effect_sigma", "Infinity", ["0.05", "Infinity"]),
        ("wage.employer_effect_sigma", "NaN", None),
        ("wage.flat_scale_share", "1.2", ["0.10", "1.2"]),
    ],
)
def test_t2_a_word_an_endless_number_and_a_share_above_one_refuse(
    tmp_path: Path, key: str, value: str, bounds: list[str] | None
) -> None:
    raw = loaded()
    raw[key]["value"] = value
    raw[key]["sweep"].append(value)
    raw[key]["range"] = bounds or raw[key]["range"]
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(write_manifest(tmp_path / "wrong.yaml", raw))


def test_t2_reader_gives_level_rates_and_the_two_month_rates() -> None:
    found = read_wage_realism_rates(MANIFEST)
    rows = document_rows()
    assert isinstance(found.level, LevelRates)
    assert found.level.employer_effect_sigma == Decimal(
        rows["wage.employer_effect_sigma"][0]
    )
    assert found.level.flat_scale_share == Fraction(rows["wage.flat_scale_share"][0])
    assert found.level.heap_at_minimum == Fraction(rows["wage.heap_at_minimum"][0])
    assert found.level.nominal_drift == Fraction(rows["wage.nominal_drift"][0])
    assert found.zero_pay_rate == Fraction(rows["wage.zero_pay_rate"][0])
    assert found.late_filing_rate == Fraction(rows["wage.late_filing_rate"][0])
    assert type(found.level.employer_effect_sigma) is Decimal
    assert type(found.level.flat_scale_share) is Fraction
    assert type(found.zero_pay_rate) is Fraction
    assert type(found.late_filing_rate) is Fraction
    text = read_wage_realism_rates.__doc__ or ""
    assert "WageRates" in text or "PartRates" in text
    assert "0242" in text


def test_t2_missing_key_refuses(tmp_path: Path) -> None:
    raw = loaded()
    assert "wage.zero_pay_rate" in raw
    raw.pop("wage.zero_pay_rate")
    with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
        read_wage_realism_rates(write_manifest(tmp_path / "missing.yaml", raw))


def test_t2_doubled_key_refuses(tmp_path: Path) -> None:
    body = MANIFEST.read_text(encoding="utf-8")
    raw = loaded()
    assert "wage.late_filing_rate" in raw
    extra = yaml.safe_dump({"wage.late_filing_rate": raw["wage.late_filing_rate"]})
    path = tmp_path / "doubled.yaml"
    path.write_text(body + "\n" + extra, encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^duplicate_calibration$"):
        read_wage_realism_rates(path)


def test_t2_another_status_refuses(tmp_path: Path) -> None:
    raw = loaded()
    assert "wage.heap_at_minimum" in raw
    raw["wage.heap_at_minimum"] = {
        "status": "ANCHORED",
        "value": raw["wage.heap_at_minimum"]["value"],
        "source_ids": ["invented"],
    }
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(write_manifest(tmp_path / "status.yaml", raw))


def test_t2_value_outside_its_range_refuses(tmp_path: Path) -> None:
    raw = loaded()
    assert "wage.flat_scale_share" in raw
    high = Fraction(str(raw["wage.flat_scale_share"]["range"][-1]))
    outside = format(high + Fraction(1, 100), "f")
    raw["wage.flat_scale_share"]["value"] = outside
    raw["wage.flat_scale_share"]["sweep"] = [
        *raw["wage.flat_scale_share"]["sweep"],
        outside,
    ]
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_wage_realism_rates(write_manifest(tmp_path / "range.yaml", raw))


def test_t2_unreadable_manifest_refuses(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
        read_wage_realism_rates(path)


def test_t2_binary_fraction_is_not_used() -> None:
    found = read_wage_realism_rates(MANIFEST)
    rows = document_rows()
    sigma = rows["wage.employer_effect_sigma"][0]
    share = rows["wage.zero_pay_rate"][0]
    assert found.level.employer_effect_sigma == Decimal(sigma)
    assert found.level.employer_effect_sigma != Decimal(float(sigma))
    assert found.zero_pay_rate == Fraction(share)
    assert found.zero_pay_rate != Fraction(float(share))


def _employer_spread(rows) -> Decimal:
    by_employer: dict[str, list[Decimal]] = defaultdict(list)
    for row in rows:
        by_employer[row.establishment_id].append(row.basic)
    means = [sum(values) / len(values) for values in by_employer.values()]
    centre = sum(means) / len(means)
    return sum((mean - centre) ** 2 for mean in means)


def _flat_employers(bundle, rows) -> int:
    occupation = {
        (spell["person_id"], spell["establishment_id"], spell["start"]): spell[
            "occupation_group"
        ]
        for spell in bundle["spells"]
    }
    groups: dict[tuple[str, str], set[Decimal]] = defaultdict(set)
    for row in rows:
        key = (row.person_id, row.establishment_id, row.spell_start)
        groups[(row.establishment_id, occupation[key])].add(row.basic)
    mixed = {est for (est, _group), basics in groups.items() if len(basics) > 1}
    flat = {est for (est, _group), basics in groups.items() if len(basics) == 1}
    return len(flat - mixed)


def test_t3_employer_effect_moves_spread_between_employers(tmp_path: Path) -> None:
    bundle = world()
    spreads = []
    nets = []
    for value in sweep_of("wage.employer_effect_sigma"):
        rates = realism_at(tmp_path, "wage.employer_effect_sigma", value)
        rows = levels_of(bundle, seed=SEED, level_rates=rates.level)
        spreads.append(_employer_spread(rows))
        nets.append(
            tuple(
                (row.person_id, row.establishment_id, row.spell_start, row.net)
                for row in rows
            )
        )
    _moved(spreads)
    assert nets[0] == nets[1] == nets[2]


def _flat_world() -> dict[str, object]:
    december, reference, spells, employers = [], [], [], []
    sample = world()["employers"][0]  # type: ignore[index]
    for emp in range(FLAT_EMPLOYERS):
        establishment = _eid(emp)
        employers.append(type(sample)(establishment, "SYN-ACT-A", "SYN-SEC"))
        for worker in range(4):
            person = _pid(emp * 4 + worker)
            basic = f"{2100 + emp * 10 + worker:.2f}"
            december.append(
                {
                    "person_id": person,
                    "establishment_id": establishment,
                    "occupation_group": "7",
                }
            )
            reference.append(
                {
                    "person_id": person,
                    "establishment_id": establishment,
                    "reference_net_qar": "2800.00",
                    "reference_basic_qar": basic,
                }
            )
            spells.append(
                {
                    "person_id": person,
                    "establishment_id": establishment,
                    "start": "2025-01-01",
                    "end": "",
                    "occupation_group": "7",
                }
            )
    return {
        "december": december,
        "reference": reference,
        "spells": spells,
        "last_staffed": {},
        "employers": tuple(employers),
    }


def test_t4_flat_scale_moves_employers_with_one_basic(tmp_path: Path) -> None:
    bundle = _flat_world()
    counts, identities = [], []
    for value in sweep_of("wage.flat_scale_share"):
        rates = realism_at(tmp_path, "wage.flat_scale_share", value)
        rows = levels_of(bundle, seed=SEED, level_rates=rates.level)
        counts.append(_flat_employers(bundle, rows))
        identities.append(
            tuple((row.person_id, row.establishment_id, row.net) for row in rows)
        )
    _moved(counts)
    assert identities[0] == identities[1] == identities[2]


def _heap_world() -> dict[str, object]:
    bundle = world()
    december = list(bundle["december"])  # type: ignore[arg-type]
    reference = list(bundle["reference"])  # type: ignore[arg-type]
    spells = list(bundle["spells"])  # type: ignore[arg-type]
    employers = list(bundle["employers"])  # type: ignore[arg-type]
    for index in range(HEAP_PEOPLE):
        person = f"SYN-P-HP{index:02d}"
        establishment = f"SYN-E-HP{index:02d}"
        december.append(
            {
                "person_id": person,
                "establishment_id": establishment,
                "occupation_group": "7",
            }
        )
        reference.append(
            {
                "person_id": person,
                "establishment_id": establishment,
                "reference_net_qar": "1500.00",
                "reference_basic_qar": "1200.00",
            }
        )
        spells.append(
            {
                "person_id": person,
                "establishment_id": establishment,
                "start": "2025-01-01",
                "end": "",
                "occupation_group": "7",
            }
        )
        employers.append(type(employers[0])(establishment, "SYN-ACT-A", "SYN-SEC"))
    bundle["december"] = december
    bundle["reference"] = reference
    bundle["spells"] = spells
    bundle["employers"] = tuple(employers)
    return bundle


def test_t5_heaping_moves_count_at_minimum_below_the_line(tmp_path: Path) -> None:
    bundle = _heap_world()
    line = Decimal(WAGE_HEAP_BELOW)
    amount = Decimal(WAGE_HEAP_AMOUNT)
    assert HEAP_BELOW == line and HEAP_AMOUNT == amount
    counts, above = [], []
    reference_basic = {
        (row["person_id"], row["establishment_id"]): Decimal(row["reference_basic_qar"])
        for row in bundle["reference"]  # type: ignore[union-attr]
    }
    for value in sweep_of("wage.heap_at_minimum"):
        rates = realism_at(tmp_path, "wage.heap_at_minimum", value)
        plain = LevelRates(
            rates.level.employer_effect_sigma,
            rates.level.flat_scale_share,
            Fraction(0),
            rates.level.nominal_drift,
        )
        before = {
            (row.person_id, row.establishment_id, row.spell_start): row.basic
            for row in levels_of(bundle, seed=SEED, level_rates=plain)
        }
        rows = levels_of(bundle, seed=SEED, level_rates=rates.level)
        below = [
            row
            for row in rows
            if before[(row.person_id, row.establishment_id, row.spell_start)] < line
        ]
        counts.append(sum(row.basic == amount for row in below))
        above.append(
            tuple(
                row.basic
                for row in rows
                if reference_basic.get((row.person_id, row.establishment_id), line)
                >= line
            )
        )
        assert all(
            row.basic != amount
            or reference_basic.get((row.person_id, row.establishment_id), line) < line
            or (row.person_id, row.establishment_id) not in reference_basic
            for row in rows
        )
    _moved(counts)
    assert above[0] == above[1] == above[2]


def _zero_months(rate: Fraction) -> list:
    wage = invented_rates(zero_pay_rate=rate)
    rows = []
    for month in WINDOW:
        for index in range(ZERO_PEOPLE):
            rows.append(
                pay(
                    _pid(index),
                    "1900.00",
                    "1500.00",
                    HOUSING_OWN,
                    wage,
                    month=month,
                    days=DAYS,
                    establishment=_eid(0),
                    seed=SEED,
                )
            )
    return rows


def test_t6_zero_pay_moves_delayed_months(tmp_path: Path) -> None:
    counts, kept = [], []
    for value in sweep_of("wage.zero_pay_rate"):
        rates = realism_at(tmp_path, "wage.zero_pay_rate", value)
        rows = _zero_months(rates.zero_pay_rate)
        delayed = [row for row in rows if row.payment_type == DELAYED]
        counts.append(len(delayed))
        assert all(row.net_salary == ZERO_NET for row in delayed)
        assert all(row.working_days == DAYS for row in delayed)
        kept.append(tuple((row.basic_salary, row.working_days) for row in rows))
    _moved(counts)
    assert kept[0] == kept[1] == kept[2]


def _late_people(establishment_index: int) -> tuple[str, str]:
    return _pid(establishment_index * 2), _pid(establishment_index * 2 + 1)


def _late_month(month: str) -> tuple[MonthRecord, ...]:
    rows = []
    for index in range(LATE_EMPLOYERS):
        establishment = _eid(index)
        for person in _late_people(index):
            pay_row = pay(
                person,
                "3000.00",
                "2400.00",
                HOUSING_OWN,
                invented_rates(),
                month=month,
                days=DAYS,
                establishment=establishment,
                seed=SEED,
            )
            rows.append(MonthRecord(establishment, person, month, pay_row))
    return tuple(rows)


def _late_world():
    for month in WINDOW:
        yield _late_month(month)


def test_t7_late_filing_leaves_whole_december_files(tmp_path: Path) -> None:
    late_counts, other_months = [], []
    registers = tuple(
        RegisterMonth(month, frozenset(_eid(index) for index in range(LATE_EMPLOYERS)))
        for month in WINDOW
    )
    for index, value in enumerate(sweep_of("wage.late_filing_rate")):
        rates = realism_at(tmp_path, "wage.late_filing_rate", value)
        root = tmp_path / f"late{index}"
        result = write(
            root,
            _late_world(),
            rate=rates.late_filing_rate,
            seed=SEED,
            registers=registers,
        )
        assert result.report.verdict == "pass"
        files = table(root / "feed", "salary_file")
        december = {
            row["employer_establishment_id"]
            for row in files
            if row["salary_month"] == DECEMBER
        }
        late_counts.append(LATE_EMPLOYERS - len(december))
        assert result.late_employers == late_counts[-1]
        other_months.append(
            tuple(
                (
                    row["employer_establishment_id"],
                    row["salary_month"],
                    row["record_count"],
                )
                for row in files
                if row["salary_month"] != DECEMBER
            )
        )
        records = table(root / "feed", "salary_record")
        december_ids = {
            row["file_id"] for row in files if row["salary_month"] == DECEMBER
        }
        filed_people = {
            row["person_id"] for row in records if row["file_id"] in december_ids
        }
        missing = {_eid(index) for index in range(LATE_EMPLOYERS)} - december
        expected_people = {
            person for item in december for person in _late_people(int(item[-4:]))
        }
        assert filed_people == expected_people
        assert all(
            person not in filed_people
            for employer in missing
            for person in _late_people(int(employer[-4:]))
        )
    _moved(late_counts)
    assert other_months[0] == other_months[1] == other_months[2]


def test_t8_joiner_rate_moves_month_starts(tmp_path: Path) -> None:
    starts, ends = [], []
    for value in sweep_of("wage.joiner_rate"):
        rates = flow_at(tmp_path, "wage.joiner_rate", value)
        flows = flow_table(FLOW_SIZE, {}, rates).flows
        starts.append(sum(flow.starts for flow in flows))
        ends.append(rates.leaver)
        for index, flow in enumerate(flows[:-2]):
            assert flows[index + 1].starts == round(rates.joiner * flow.stock)
    _moved(starts)
    assert ends[0] == ends[1] == ends[2]


def test_t9_leaver_rate_moves_month_ends(tmp_path: Path) -> None:
    ends, starts = [], []
    for value in sweep_of("wage.leaver_rate"):
        rates = flow_at(tmp_path, "wage.leaver_rate", value)
        flows = flow_table(FLOW_SIZE, {}, rates).flows
        ends.append(sum(flow.ends for flow in flows))
        starts.append(rates.joiner)
        previous = flows[0].stock
        for flow in flows[:-1]:
            assert flow.ends == round(rates.leaver * previous)
            previous = flow.stock
    _moved(ends)
    assert starts[0] == starts[1] == starts[2]


def test_t10_mover_share_moves_month_movers(tmp_path: Path) -> None:
    movers, ends = [], []
    joiner_high = sweep_of("wage.joiner_rate")[-1]
    for value in sweep_of("wage.mover_share"):
        raw = loaded()
        raw["wage.mover_share"]["value"] = value
        raw["wage.joiner_rate"]["value"] = joiner_high
        path = write_manifest(tmp_path / f"mover-{value}.yaml", raw)
        read_wage_realism_rates(path)
        rates = read_flow_rates(path)
        flows = flow_table(FLOW_SIZE, {}, rates).flows
        movers.append(sum(flow.movers for flow in flows))
        ends.append(tuple(flow.ends for flow in flows))
        for flow in flows[:-1]:
            assert flow.movers == round(rates.mover_share * flow.ends)
            assert flow.starts != flow.ends
    _moved(movers)
    assert ends[0] == ends[1] == ends[2]


def test_fixed_draws_keep_the_lower_rate_choices(tmp_path: Path) -> None:
    low, _mid, high = sweep_of("wage.zero_pay_rate")
    low_rows = _zero_months(
        realism_at(tmp_path, "wage.zero_pay_rate", low).zero_pay_rate
    )
    high_rows = _zero_months(
        realism_at(tmp_path, "wage.zero_pay_rate", high).zero_pay_rate
    )
    low_ids = {
        index for index, row in enumerate(low_rows) if row.payment_type == DELAYED
    }
    high_ids = {
        index for index, row in enumerate(high_rows) if row.payment_type == DELAYED
    }
    assert low_ids <= high_ids
    low_h, _m, high_h = sweep_of("wage.heap_at_minimum")
    bundle = _heap_world()
    chosen = []
    for value in (low_h, high_h):
        rates = realism_at(tmp_path, "wage.heap_at_minimum", value)
        rows = levels_of(bundle, seed=SEED, level_rates=rates.level)
        chosen.append(
            {
                row.person_id
                for row in rows
                if row.basic == Decimal(WAGE_HEAP_AMOUNT)
                and row.person_id.startswith("SYN-P-HP")
            }
        )
    assert chosen[0] <= chosen[1]
    low_f, _mf, high_f = sweep_of("wage.flat_scale_share")
    flat_bundle = _flat_world()
    flat_sets = []
    for value in (low_f, high_f):
        rates = realism_at(tmp_path, "wage.flat_scale_share", value)
        rows = levels_of(flat_bundle, seed=SEED, level_rates=rates.level)
        occupation = {
            (spell["person_id"], spell["establishment_id"], spell["start"]): spell[
                "occupation_group"
            ]
            for spell in flat_bundle["spells"]  # type: ignore[union-attr]
        }
        groups: dict[tuple[str, str], set[Decimal]] = defaultdict(set)
        for row in rows:
            key = (row.person_id, row.establishment_id, row.spell_start)
            groups[(row.establishment_id, occupation[key])].add(row.basic)
        mixed = {est for (est, _g), basics in groups.items() if len(basics) > 1}
        flat = {est for (est, _g), basics in groups.items() if len(basics) == 1}
        flat_sets.append(flat - mixed)
    assert flat_sets[0] <= flat_sets[1]
    low_l, _ml, high_l = sweep_of("wage.late_filing_rate")
    late_sets = []
    registers = tuple(
        RegisterMonth(month, frozenset(_eid(index) for index in range(LATE_EMPLOYERS)))
        for month in WINDOW
    )
    for run, value in enumerate((low_l, high_l)):
        rates = realism_at(tmp_path, "wage.late_filing_rate", value)
        root = tmp_path / f"late-fixed{run}"
        write(
            root,
            _late_world(),
            rate=rates.late_filing_rate,
            seed=SEED,
            registers=registers,
        )
        files = table(root / "feed", "salary_file")
        december = {
            row["employer_establishment_id"]
            for row in files
            if row["salary_month"] == DECEMBER
        }
        late_sets.append({_eid(emp) for emp in range(LATE_EMPLOYERS)} - december)
    assert late_sets[0] <= late_sets[1]


def _realism_literals(path: Path) -> list[str]:
    rows = document_rows()
    banned = set()
    for value, bounds, sweep in rows.values():
        banned.update(
            item for item in (value, *bounds, *sweep) if item not in {"0", "1"}
        )
    found = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and str(node.value) in banned:
            found.append(f"{path.name}:{node.lineno}")
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            found.append(f"{path.name}:{node.lineno}")
    return found


def test_t11_changed_modules_hold_no_realism_number(tmp_path: Path) -> None:
    assert _realism_literals(READER) == []
    planted = tmp_path / "planted.py"
    token = document_rows()["wage.employer_effect_sigma"][0]
    planted.write_text(f'RATE = "{token}"\n', encoding="utf-8")
    assert _realism_literals(planted) == ["planted.py:1"]


def test_level_rates_from_reader_have_no_defaults() -> None:
    with pytest.raises(TypeError):
        LevelRates()  # type: ignore[call-arg]
    found = read_wage_realism_rates(MANIFEST)
    assert found.sha256
