import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.test_worldgen_stock_survivors_seam import (
    built_folder,
    cell,
    expand_with_licences,
    fixture,
    folder_record,
    licence_row,
    pooled_table,
    rewrite_table,
)

from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.inputs import WorldRefusal


def reference_selection(
    groups: tuple[str, ...], integer_weights: tuple[int, ...], draw: int
) -> str:
    group = groups[-1]
    for candidate, integer_weight in zip(groups, integer_weights, strict=True):
        if draw < integer_weight:
            group = candidate
            break
        draw -= integer_weight
    return group


@pytest.mark.parametrize(
    "integer_weights", [(1,), (1, 1, 1), (0, 1, 0, 2), (2, 0, 3, 5)]
)
def test_nationality_selection_matches_old_loop_for_every_draw(
    integer_weights: tuple[int, ...],
) -> None:
    groups = tuple(f"syn_{index}" for index in range(len(integer_weights)))
    for draw in range(sum(integer_weights)):
        assert stock._select_nationality_group(groups, integer_weights, draw) == (
            reference_selection(groups, integer_weights, draw)
        )


def test_licence_refusals_have_no_nested_refusal(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    table = pooled_table(args, (cell("1", "*", "s01_09", 1, 1),))
    cache = tmp_path / "licences.json"
    cases: list[tuple[str, Any, str, type[OSError] | None]] = [
        ("wrong_hash", [licence_row("SYN-code", 1)], "0" * 64, None),
        ("not_list", {"SYN": "not-a-list"}, "", None),
        ("row_number", [1], "", None),
        ("missing_cache", None, "0" * 64, OSError),
    ]
    for name, payload, digest, context_type in cases:
        if payload is None:
            cache.unlink(missing_ok=True)
        else:
            cache.write_text(json.dumps(payload))
        actual_digest = digest or hashlib.sha256(cache.read_bytes()).hexdigest()
        with pytest.raises(WorldRefusal) as caught:
            expand_with_licences(args, table, cache, actual_digest, {"SYN-code": "A"})
        assert str(caught.value) == "licence_input", name
        if context_type is None:
            assert caught.value.__context__ is None, name
        else:
            assert isinstance(caught.value.__context__, context_type), name
        assert not isinstance(caught.value.__context__, WorldRefusal), name


def test_seam_carriage_return_round_trips_byte_for_byte(tmp_path: Path) -> None:
    initial = tmp_path / "initial"
    result = stock.build_december_stock(
        *fixture(tmp_path),
        seed="SYN",
        destination=initial,
        input_record=stock_record(fixture(tmp_path)[1]),
    )
    rows = [dict(row) for row in result.stock]
    changed_establishment = rows[0]["establishment_id"]
    for row in rows:
        if row["establishment_id"] == changed_establishment:
            row["registration_number"] = "SYN\rpart"
    register_keys = {
        row["establishment_id"]: row["registration_number"] for row in rows
    }
    sidecar = json.loads((initial / "december.json").read_bytes())
    sidecar.pop("sha256")
    sidecar["tables"] = {}
    folder = tmp_path / "out"
    stock._write_seam(
        folder,
        tuple(rows),
        result.targets,
        sidecar,
        input_record=stock_record(fixture(tmp_path)[1]),
    )
    path = folder / "december_stock.csv"
    assert b'"SYN\rpart"' in path.read_bytes()
    restored = stock.read_december_stock(
        folder, register_keys, input_record=stock_record(fixture(tmp_path)[1])
    )
    assert restored.stock[0]["registration_number"] == "SYN\rpart"


def test_seam_short_row_refuses_schema_before_sorting(tmp_path: Path) -> None:
    folder = built_folder(tmp_path)
    path = folder / "december_stock.csv"
    with path.open(newline="") as handle:
        rows = list(csv.reader(handle))
    rows = [rows[0], rows[1][:-1], rows[1]]
    rewrite_table(folder, path.name, rows)
    with pytest.raises(WorldRefusal) as caught:
        stock.read_december_stock(folder, {}, input_record=folder_record(folder))
    assert str(caught.value) == "seam_schema"
