"""The page and the product read the same six invented card answers.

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
)
# Invented releases whose fact IDs avoid runs of eight or eleven digits.
RELEASES = {"pay_sheet": "06b9", "residents_sheet": "01da", "licence_changes": "000b"}
CALL_ID = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"


def _answer(name):
    make, tool, args = ANSWERS[name]
    store = BothStore() if tool == "pay_sheet" else make()
    store.release_id = RELEASES[tool] * 16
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
