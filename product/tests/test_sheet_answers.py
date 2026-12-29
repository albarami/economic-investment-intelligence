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
}
CALL_ID = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"


def _marked():
    counts = t1_counts()
    del counts[MONTHS[2], "bus"]
    return store_with(transit_rows(counts, flagged=frozenset({(LAST, "bus")})))


def _answer(name):
    make, tool, args = (
        (_marked, "transit_sheet", {"mode": "bus"})
        if name == "marked transit"
        else ANSWERS[name]
    )
    store = BothStore() if tool == "pay_sheet" else make()
    # These invented publication titles, like the real card's, are reader text.
    for source in store.tables["source_registry"]:
        if source["source_id"] == "transit_monthly":
            source["title"] = "SYN monthly public transport users"
        if source["source_id"] == "sec_hr_size":
            source["title"] = "SYN survey of hotels and restaurants"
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
