"""Invented place files alone supply visitor placement counts."""

import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    chain_for,
    frame_for,
    hotel_rows,
    occupancy_chain,
    place,
    write_manifest,
)

from eii_custodian.mobility.models import CellWeight, MobilityRefusal
from eii_custodian.mobility.visitor_places import visitor_levels_from_places
from eii_custodian.mobility.visitors import (
    Figure,
    RoomGuestCarry,
    visitor_levels,
)

REVIEWED = frozenset({"SYN-lodging", "SYN-shop"})
LODGING = frozenset({"SYN-lodging"})


def _inputs(directory: Path):
    manifest = directory / "manifest.yaml"
    write_manifest(manifest, years=(2031, 2032))
    path = directory / "places.jsonl"
    rows = (
        ("SYN-north-first", "SYN-lodging", 201),
        ("SYN-north-second", "SYN-lodging", 202),
        ("SYN-north-third", "SYN-lodging", 202),
        ("SYN-north-shop-first", "SYN-shop", 201),
        ("SYN-north-shop-second", "SYN-shop", 202),
        ("SYN-south", "SYN-lodging", 203),
        ("SYN-east-first", "SYN-shop", 205),
        ("SYN-east-second", "SYN-shop", 206),
        ("SYN-east-third", "SYN-shop", 206),
        ("SYN-east-fourth", "SYN-shop", 206),
    )
    path.write_text(
        "".join(
            json.dumps({"place_id": key, "category": category, "cell": cell}) + "\n"
            for key, category, cell in rows
        ),
        encoding="utf-8",
    )
    return (
        chain_for(hotel_rows(), HOTEL_SOURCE),
        occupancy_chain("1/3"),
        manifest,
        frame_for(),
        path,
    )


def test_place_file_alone_gives_exact_levels_weights_shares_fallback_and_figures(
    tmp_path: Path,
) -> None:
    hotels, occupancy, manifest, frame, path = _inputs(tmp_path)
    actual = visitor_levels_from_places(
        hotels,
        occupancy,
        manifest,
        frame,
        path,
        REVIEWED,
        LODGING,
        refused_keys=frozenset(),
        venue_keys=frozenset(),
    )
    manual = visitor_levels(
        hotels,
        occupancy,
        manifest,
        frame,
        (
            place("zone-alpha", 201, "all", 2),
            place("zone-alpha", 201, "lodging", 1),
            place("zone-alpha", 202, "all", 3),
            place("zone-alpha", 202, "lodging", 2),
            place("zone-beta", 203, "all", 1),
            place("zone-beta", 203, "lodging", 1),
            place("zone-east", 205, "all", 1),
            place("zone-east", 206, "all", 3),
        ),
        refused_keys=frozenset(),
        venue_keys=frozenset(),
    )
    assert actual == manual
    assert actual.zone_visitors == (
        ("zone-alpha", Fraction(1)),
        ("zone-beta", Fraction(2)),
        ("zone-east", Fraction(1)),
    )
    assert actual.cell_visitors == (
        ("zone-east", 205, Fraction(1, 4)),
        ("zone-east", 206, Fraction(3, 4)),
        ("zone-alpha", 201, Fraction(1, 3)),
        ("zone-alpha", 202, Fraction(2, 3)),
        ("zone-beta", 203, Fraction(2)),
    )
    assert actual.cell_weights == (
        CellWeight("zone-east", 205, "lodging", Decimal(1)),
        CellWeight("zone-east", 206, "lodging", Decimal(3)),
        CellWeight("zone-alpha", 201, "lodging", Decimal(1)),
        CellWeight("zone-alpha", 202, "lodging", Decimal(2)),
        CellWeight("zone-beta", 203, "lodging", Decimal(1)),
    )
    assert (
        actual.supply_shares
        == actual.simulated_shares
        == (
            ("muni-east", Fraction(1, 4)),
            ("muni-north", Fraction(1, 4)),
            ("muni-south", Fraction(1, 2)),
        )
    )
    assert actual.fallback_codes == ("muni-east",)
    assert actual.figures == (
        Figure("area", "muni-east", Fraction(1, 4), "Public", "observed", "calculated"),
        Figure(
            "area", "muni-north", Fraction(1, 4), "Public", "observed", "calculated"
        ),
        Figure(
            "area", "muni-south", Fraction(1, 2), "Public", "observed", "calculated"
        ),
        Figure("area", "muni-east", Fraction(1, 4), "Simulated", "observed", ""),
        Figure("area", "muni-north", Fraction(1, 4), "Simulated", "observed", ""),
        Figure("area", "muni-south", Fraction(1, 2), "Simulated", "observed", ""),
        Figure("area", "zone-alpha", Fraction(1), "Simulated", "observed", ""),
        Figure("area", "zone-beta", Fraction(2), "Simulated", "observed", ""),
        Figure("area", "zone-east", Fraction(1), "Simulated", "observed", ""),
    )
    assert actual.digests == (
        hotels.sha256,
        occupancy.sha256,
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
    )


@pytest.mark.parametrize(
    "row,reason",
    (
        ({"zone": "zone-alpha", "cell": 201, "kind": "all", "count": 9}, "input_shape"),
        (
            {"place_id": "SYN-outside", "category": "SYN-shop", "cell": 999},
            "outside_frame",
        ),
    ),
    ids=("count_rows_are_not_places", "place_outside_frame"),
)
def test_count_rows_and_places_outside_frame_are_refused_by_closed_reason(
    tmp_path: Path,
    row: dict[str, object],
    reason: str,
) -> None:
    hotels, occupancy, manifest, frame, path = _inputs(tmp_path)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    with pytest.raises(MobilityRefusal) as caught:
        visitor_levels_from_places(
            hotels,
            occupancy,
            manifest,
            frame,
            path,
            REVIEWED,
            LODGING,
            refused_keys=frozenset(),
            venue_keys=frozenset(),
        )
    assert caught.value.reason == reason


@pytest.mark.parametrize(
    "carry,venue_keys,reason",
    (
        (
            RoomGuestCarry(Fraction(1), Fraction(1), "00"),
            frozenset(),
            "source_hash",
        ),
        (None, frozenset({"zone-alpha"}), "named_place"),
    ),
    ids=("carry_is_handed_on", "venue_keys_are_handed_on"),
)
def test_carry_and_venue_keys_reach_the_visitor_allocation(
    tmp_path: Path,
    carry: RoomGuestCarry | None,
    venue_keys: frozenset[str],
    reason: str,
) -> None:
    hotels, occupancy, manifest, frame, path = _inputs(tmp_path)
    with pytest.raises(MobilityRefusal) as caught:
        visitor_levels_from_places(
            hotels,
            occupancy,
            manifest,
            frame,
            path,
            REVIEWED,
            LODGING,
            refused_keys=frozenset(),
            carry=carry,
            venue_keys=venue_keys,
        )
    assert caught.value.reason == reason


@pytest.mark.parametrize(
    "source,violations",
    (
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            0,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=OTHER_UNWRITTEN):\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=frozenset()):\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " visitor_levels(refused_keys=frozenset())\n",
            1,
        ),
        (
            "visitor_levels_from_places(a, b, c, d, e, f, g, refused_keys=frozenset())\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " refused_keys = frozenset()\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def other(*, refused_keys=S1_UNWRITTEN):\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " (lambda other: visitor_levels(refused_keys=refused_keys))(1)\n",
            0,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " (lambda refused_keys: visitor_levels(refused_keys=refused_keys))(frozenset())\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " (lambda refused_keys=frozenset(): visitor_levels(refused_keys=refused_keys))()\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " try:\n"
            "  run()\n"
            " except ValueError as refused_keys:\n"
            "  visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " from other import empty as refused_keys\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " import refused_keys\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " match run():\n"
            "  case refused_keys:\n"
            "   visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " match run():\n"
            "  case [*refused_keys]:\n"
            "   visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " match run():\n"
            "  case {**refused_keys}:\n"
            "   visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " def refused_keys(): ...\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " class refused_keys: ...\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " del refused_keys\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
        (
            "def visitor_levels_from_rows(*, refused_keys=S1_UNWRITTEN):\n"
            " global refused_keys\n"
            " visitor_levels(refused_keys=refused_keys)\n",
            1,
        ),
    ),
    ids=(
        "unchanged_forwarding",
        "other_default_name",
        "narrowed_default",
        "narrowed_forwarding",
        "narrowed_adapter_call",
        "reassigned_parameter",
        "other_function",
        "lambda_with_another_name",
        "lambda_parameter",
        "lambda_default",
        "except_name",
        "import_alias",
        "import_name",
        "match_capture",
        "match_star",
        "match_rest",
        "nested_function",
        "nested_class",
        "deleted",
        "global_name",
    ),
)
def test_unwritten_guard_allows_only_unchanged_forwarding_and_guards_new_entry(
    tmp_path: Path,
    source: str,
    violations: int,
) -> None:
    from custodian.tests.test_mobility_visitors import _guard_calls

    (tmp_path / "invented.py").write_text(source, encoding="utf-8")
    assert len(_guard_calls(tmp_path)) == violations


@pytest.mark.parametrize(
    "source",
    (
        "movement_request(refused_keys=frozenset())\n",
        "def movement_request(*, refused_keys=S1_UNWRITTEN):\n"
        " visitor_levels(refused_keys=refused_keys)\n",
        "def visitor_levels_from_places(*, refused_keys=S1_UNWRITTEN):\n"
        " visitor_levels_from_places(refused_keys=refused_keys)\n",
    ),
)
def test_unwritten_guard_refuses_wrong_forwarding_pair(tmp_path, source):
    from custodian.tests.test_mobility_visitors import _guard_calls

    (tmp_path / "invented.py").write_text(source)
    assert len(_guard_calls(tmp_path)) == 1


@pytest.mark.parametrize(
    "caller",
    (
        "movement_request",
        "visitor_levels_from_places",
        "visitor_levels_from_rows",
    ),
)
@pytest.mark.parametrize(
    "called",
    (
        "visitor_levels",
        "visitor_levels_from_places",
        "visitor_levels_from_rows",
    ),
)
def test_forwarding_pairs_are_closed(tmp_path, caller, called):
    from custodian.tests.test_mobility_visitors import _guard_calls

    allowed = {
        ("movement_request", "visitor_levels_from_rows"),
        ("visitor_levels_from_places", "visitor_levels_from_rows"),
        ("visitor_levels_from_rows", "visitor_levels"),
    }
    source = (
        f"def {caller}(*, refused_keys=S1_UNWRITTEN):\n"
        f" {called}(refused_keys=refused_keys)\n"
    )
    (tmp_path / "invented.py").write_text(source)
    assert len(_guard_calls(tmp_path)) == (0 if (caller, called) in allowed else 1)
