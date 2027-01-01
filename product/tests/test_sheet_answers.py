"""The page and the product read the same invented card answers.

To regenerate by hand, run python -m product.tests.test_sheet_answers --write
from the root, then format the JSON with the web formatter.
"""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from product.tests.pay_reads_support import BothStore
from product.tests.test_card_admission import ANSWERS
from product.tests.test_market_reads import card, mount_for
from product.tests.transit_reads_support import (
    LAST,
    MONTHS,
    store_with,
    t1_counts,
    transit_rows,
)
from product.tests.visit_reads_support import (
    SOURCE_HEALTH,
    SOURCE_MUSEUM,
    VisitStore,
    centre,
    museum,
    museum_year,
    t1_centres,
)
from product.tests.visit_reads_support import (
    store_with as visit_store,
)

from eii_product.api.release import _source_pages, lineage_answer
from eii_product.api.results import make_answer
from eii_product.ledger.local import LocalLedger

FIXTURE = Path("web/tests/fixtures/sheet-answers.json")
CASES = (
    "pay",
    "pay of a group",
    "residents",
    "residents here",
    "changes",
    "changes here",
    "transit",
    "transit of a mode",
    "sizes of a pair",
    "marked transit",
    "visits of centres",
    "visits of museums",
    "visits of a centre",
    "visits of a museum with gaps",
    "visits of a noted museum",
    "visits of incomplete museums",
    "visits of an incomplete museum",
)
# Invented releases whose fact IDs avoid runs of eight or eleven digits.
RELEASES = {
    "pay_sheet": "06b9",
    "residents_sheet": "01da",
    "licence_changes": "000b",
    "transit_sheet": "e002",
    "business_size_sheet": "e015",
    "transit of a mode": "e005",
    "marked transit": "e009",
    "visits of centres": "e021",
    "visits of museums": "e022",
    "visits of a centre": "e023",
    "visits of a museum with gaps": "e024",
    "visits of a noted museum": "e025",
    "visits of incomplete museums": "e026",
    "visits of an incomplete museum": "e027",
    "visits_sheet": "e021",
}
CALL_ID = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"


def _marked():
    counts = t1_counts()
    del counts[MONTHS[2], "bus"]
    return store_with(transit_rows(counts, flagged=frozenset({(LAST, "bus")})))


def _gapped_museum():
    """One museum: a year without rows, and a later year missing one month."""
    rows = [
        *museum_year(9, "2020", 10),
        *museum_year(9, "2021", 10),
        *museum_year(9, "2023", [10] * 11 + [None]),
        *museum_year(9, "2024", 10),
        *t1_centres(),
    ]
    return visit_store(rows)


def _incomplete_museums():
    """Two museums, each one month short of a whole year."""
    rows = [
        *museum_year(7, "2023", [4] * 11 + [None]),
        *museum_year(8, "2024", [None] + [6] * 11),
    ]
    return visit_store(rows)


VISITS = {
    "visits of centres": (VisitStore, {"kind": "health_centres"}),
    "visits of museums": (VisitStore, {"kind": "museums"}),
    "visits of a centre": (
        VisitStore,
        {"kind": "health_centres", "venue_key": centre(2)},
    ),
    "visits of a museum with gaps": (
        _gapped_museum,
        {"kind": "museums", "venue_key": museum(9)},
    ),
    "visits of a noted museum": (
        VisitStore,
        {"kind": "museums", "venue_key": museum(3)},
    ),
    "visits of incomplete museums": (_incomplete_museums, {"kind": "museums"}),
    "visits of an incomplete museum": (
        _incomplete_museums,
        {"kind": "museums", "venue_key": museum(7)},
    ),
}


def _answer(name):
    if name in VISITS:
        make, args = VISITS[name]
        tool = "visits_sheet"
    elif name == "marked transit":
        make, tool, args = _marked, "transit_sheet", {"mode": "bus"}
    else:
        make, tool, args = ANSWERS[name]
    store = BothStore() if tool == "pay_sheet" else make()
    # These invented publication titles, like the real card's, are reader text.
    for source in store.tables["source_registry"]:
        if source["source_id"] == "transit_monthly":
            source["title"] = "SYN monthly public transport users"
        if source["source_id"] == "sec_hr_size":
            source["title"] = "SYN survey of hotels and restaurants"
        if source["source_id"] == SOURCE_HEALTH:
            source["title"] = "SYN annual patient visits of health centres"
        if source["source_id"] == SOURCE_MUSEUM:
            source["title"] = "SYN monthly visitors of museums"
    store.release_id = RELEASES.get(name, RELEASES[tool]) * 16
    for row in store.tables["release_manifest"]:
        row["release_id"] = store.release_id
    mount = mount_for(store)
    # Fix only the per-call nonce. The server assigns every fact ID and binding.
    with patch("eii_product.api.results.uuid4", return_value=CALL_ID):
        finish = make_answer(
            lambda: card(store, tool, args),
            engine=store.engine,
            arguments=args,
            prepare=mount.prepare_card,
        )
    body = json.loads(finish(MagicMock(spec=LocalLedger)).body)
    pages = _source_pages()
    chains = [
        lineage_answer(mount.opened(fact["fact_id"], None), pages)
        for fact in body["facts"]
    ]
    return {"body": body, "chains": chains}


def _answers():
    return {name: _answer(name) for name in CASES}


def test_national_examples_include_modes_sizes_and_a_marked_fall():
    answers = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert {"transit", "transit of a mode", "sizes of a pair", "marked transit"} <= set(
        answers
    )
    assert answers["transit"]["body"]["payload"]["mode"] is None
    assert answers["transit of a mode"]["body"]["payload"]["mode"] == "metro"
    assert answers["sizes of a pair"]["body"]["payload"]["activity"] == "561"
    marked = answers["marked transit"]["body"]
    months = [row for row in marked["payload"]["entries"] if row["kind"] == "month"]
    assert any(row.get("flag") == "far_from_neighbours" for row in months)
    assert any(row["status"] == "NO_DATA" for row in months)
    assert any(float(fact["value"]) < 0 for fact in marked["facts"])


def test_opening_has_the_same_restaurant_choice_and_reader_credits():
    from public_release_fixture import (
        SIZE_SOURCE,
        SIZE_TABLE,
        TRANSIT_SOURCE,
        _cards_sources,
        _opening_map,
        _resolve_tables,
    )

    table = next(t for t in _resolve_tables() if t.name == SIZE_TABLE)
    assert {r["activity_key"] for r in _opening_map(table).rows} == {"561"}
    sources = {s["source_id"]: s for s in _cards_sources(resolver=True)}
    for key in (SIZE_SOURCE, TRANSIT_SOURCE):
        assert key not in sources[key]["title"]
        assert key not in sources[key]["publisher"]


def test_visit_examples_hold_lists_gaps_and_the_name_note():
    answers = json.loads(FIXTURE.read_text(encoding="utf-8"))
    wanted = {
        "visits of centres",
        "visits of museums",
        "visits of a centre",
        "visits of a museum with gaps",
        "visits of a noted museum",
        "visits of incomplete museums",
        "visits of an incomplete museum",
    }
    assert wanted <= set(answers)
    centres = answers["visits of centres"]["body"]["payload"]
    museums = answers["visits of museums"]["body"]["payload"]
    assert centres["kind"] == "health_centres" and centres["venue_key"] is None
    assert museums["kind"] == "museums" and museums["venue_key"] is None
    assert {row["kind"] for row in centres["entries"]} == {"venue"}
    assert {row["kind"] for row in museums["entries"]} == {"venue"}
    one = answers["visits of a centre"]["body"]["payload"]
    assert one["venue_key"] == centre(2)
    assert {row["kind"] for row in one["entries"]} == {"year", "change"}
    gaps = answers["visits of a museum with gaps"]["body"]["payload"]["entries"]
    years = {row["period"]: row for row in gaps if row["kind"] == "year"}
    months = {row["period"]: row for row in gaps if row["kind"] == "month"}
    assert years["2022"]["status"] == "NO_DATA"
    assert years["2022"]["reason_key"] == "not_published"
    assert years["2023"]["status"] == "NO_DATA"
    assert years["2023"]["reason_key"] == "period_incomplete"
    assert months["2023-12"]["status"] == "NO_DATA"
    assert months["2023-12"]["reason_key"] == "not_published"
    noted = answers["visits of a noted museum"]["body"]["payload"]["entries"]
    assert noted and all(row["note"] == "name_may_continue" for row in noted)
    assert all(row["name_ar"] is None for row in museums["entries"])
    short = answers["visits of incomplete museums"]["body"]
    assert (short["status"], short["facts"]) == ("NO_DATA", [])
    assert short["payload"]["period"] == ""
    assert {
        (row["period"], row["reason_key"]) for row in short["payload"]["entries"]
    } == {("", "period_incomplete")}
    months = answers["visits of an incomplete museum"]["body"]
    assert months["status"] == "OK"
    assert len(months["facts"]) == 11
    change = months["payload"]["entries"][-1]
    assert (change["period"], change["against"]) == ("", "")
    assert change["reason_key"] == "no_earlier_year"


def test_sheet_answers_match_the_page_fixture():
    expected = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # Compare JSON types too, including false versus zero.
    assert json.dumps(_answers(), sort_keys=True, indent=2) == json.dumps(
        expected, sort_keys=True, indent=2
    )


if __name__ == "__main__" and sys.argv[1:] == ["--write"]:
    FIXTURE.write_text(
        json.dumps(_answers(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
