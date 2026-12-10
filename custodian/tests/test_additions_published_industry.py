"""Published precision boundaries on invented manufacturing rows."""

from decimal import Decimal

import pytest
from custodian.tests.test_additions_industry import (
    RECEIPT,
    WOOD,
    _entry,
    _map,
    _metals,
)

from eii_custodian.publicdata.additions import industry
from eii_custodian.publicdata.additions.build import parsers
from eii_custodian.publicdata.additions.common import AdditionError

FIELD = "value_of_production_million_qatari_riyals"


def _wood(evidence: object, investment: object = "2.5"):
    row = _metals("2019", 3, "2.5", 7)
    row[FIELD] = evidence
    row["investment_million_qatari_riyals"] = investment
    entry = _entry("mfg_industry", WOOD)
    parser = parsers()[entry.source_id]
    return parser(entry, [row], RECEIPT, _map(), {})


def test_eight_places_probe_keeps_only_stored_measures() -> None:
    fine = _wood(2.1357_9135)
    assert fine.rows == _wood(2.5).rows
    assert all(FIELD not in row for row in fine.rows)


def test_ninth_place_refuses() -> None:
    with pytest.raises(AdditionError, match=r"^measure_precision$"):
        _wood(2.135791357)


def test_stored_seventh_place_refuses() -> None:
    with pytest.raises(AdditionError, match=r"^measure_precision$"):
        _wood(2.5, Decimal("2.1357913"))


def test_other_evidence_field_keeps_six_places() -> None:
    review = _map()
    review["schemas"]["a3"]["evidence_only"]["number_of_labour"] = "number"
    row = _metals("2019", 3, "2.5", 2.1357913)
    row[FIELD] = 2.5
    entry = _entry("mfg_industry", WOOD)
    with pytest.raises(AdditionError, match=r"^measure_precision$"):
        parsers()[entry.source_id](entry, [row], RECEIPT, review, {})


def test_evidence_scale_table_is_closed() -> None:
    assert industry._MANUFACTURING_EVIDENCE_SCALES == {FIELD: 8}
    assert industry._SCALE_MANUFACTURING == 6
