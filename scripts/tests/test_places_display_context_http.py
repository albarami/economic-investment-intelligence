"""Decision 0187 agreement between the reviewed stage and both product reads."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from importlib import import_module
from pathlib import Path
from typing import Any

import custodian_tests_support  # noqa: F401 - expose invented fixtures under -P

from eii_product.api.public_layers import public_point_snapshot

stage = import_module("custodian.tests.test_places_stage")
reviewed = import_module("custodian.tests.test_places_display_context").reviewed
service = import_module("product.tests.test_tools_http").service


def test_stage_http_and_snapshot_agree_on_one_outline(
    reviewed: Path, service: tuple[Any, ...]
) -> None:
    """The test bridges invented rows. The product receives only typed store reads."""
    client, _, store, _ = service
    report = json.loads((reviewed / "build_report.json").read_text())
    expected = {"public_places:" + key for key in report["shown"]}
    source = store.tables["pub_place"][0]["source_id"]
    store.tables["pub_place_fsq"] = []
    store.tables["pub_place"] = [
        dict(
            row,
            source_id=source,
            confidence=Decimal(row["confidence"]),
            lon=Decimal(row["lon"]),
            lat=Decimal(row["lat"]),
        )
        for row in stage._lines(reviewed / "pub_place.jsonl")
    ]
    store.tables["pub_place_verification"] = [
        dict(row, source_id=source, check_date=date.fromisoformat(row["check_date"]))
        for row in stage._lines(reviewed / "pub_place_verification.jsonl")
    ]
    layer = client.get("/api/layers/public_places").json()["payload"]["layers"][0]
    snapshot = public_point_snapshot(store)["public_places"]
    assert {f["feature_id"] for f in layer["features"]} == expected
    assert {p[0] for p in snapshot} == expected
