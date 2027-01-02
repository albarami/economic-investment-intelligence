"""Planted name pairs on main's check; dropped pairs named with their reason."""

from pathlib import Path

from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.invented_register import stage_bundle, write_activity_map

from eii_custodian.publicdata.name_inventory import Contribution, check_inventory
from eii_custodian.worldgen.register.reader import read_registers

LABELS = [
    "company_a",
    "company_b",
    "sample case C1",
    "sample case C2",
    "sample case C3",
    "sample case C4",
]
ROOT = repository_root(Path(__file__))


def test_labels_file_is_the_closed_list() -> None:
    import json

    labels = json.loads(
        (ROOT / "custodian/worldgen/employment/labels.json").read_text(encoding="utf-8")
    )
    assert labels == LABELS


def test_exact_match_fails() -> None:
    result = check_inventory(
        LABELS, [Contribution("biz_register", ("company_a",), {})], 1
    )
    assert result.ok is False
    assert result.collisions == ("company_a",)


def test_case_variant_fails() -> None:
    result = check_inventory(
        LABELS, [Contribution("biz_register", ("COMPANY_A",), {})], 1
    )
    assert result.ok is False
    assert "company_a" in result.collisions


def test_distance_below_threshold_fails() -> None:
    result = check_inventory(
        LABELS, [Contribution("biz_register", ("company_b",), {})], 1
    )
    close = check_inventory(
        ["cxmpany_a"], [Contribution("biz_register", ("company_a",), {})], 2
    )
    assert result.ok is False
    assert close.ok is False


def test_at_threshold_passes() -> None:
    result = check_inventory(
        ["cxmpany_a"], [Contribution("biz_register", ("company_a",), {})], 1
    )
    assert result.ok is True


def test_arabic_letter_variant_fails() -> None:
    result = check_inventory(
        ["امل الانسان"],
        [Contribution("biz_register", ("أمل الإنسان",), {})],
        1,
    )
    assert result.ok is False


def test_containment_is_what_main_check_does() -> None:
    """Main's check refuses whole-word containment in either direction."""
    contained = check_inventory(
        ["Kite Lantern Trading"],
        [Contribution("biz_register", ("The Kite Lantern Trading Group",), {})],
        1,
    )
    assert contained.ok is False
    label_inside_longer = check_inventory(
        LABELS, [Contribution("biz_register", ("SYN Company A Trading",), {})], 1
    )
    assert label_inside_longer.ok is True


def test_dropped_pairs_of_the_old_check() -> None:
    """Dropped old pairs, each with the reason main's check differs.

    Accent variant: DAT-14 removes Latin accents, so Kité collides with Kite.
    Legal-form-only difference: main's check does not strip W.L.L. or Est.
    SYN token: main drops the whole word SYN, as the old check did; kept.
    Scale benchmark, closed-label calibration and source-family sweep: later
    name-check work, not this reader.
    """
    accents = check_inventory(
        ["Kite Lantern Trading"],
        [Contribution("biz_register", ("Kité Lantérn Trading",), {})],
        1,
    )
    assert accents.ok is False
    legal = check_inventory(
        ["Distant Aurora Logistics"],
        [Contribution("biz_register", ("Distant Aurora Logistics Est.",), {})],
        1,
    )
    assert legal.ok is False


def test_reader_names_feed_main_check(tmp_path: Path) -> None:
    bundle, pin, cells = stage_bundle(tmp_path)
    result = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    names = tuple(
        name
        for source in result.names.values()
        for group in source
        for name in group
        if name
    )
    checked = check_inventory(LABELS, [Contribution("biz_register", names, {})], 1)
    assert checked.ok is True
    planted = check_inventory(
        LABELS, [Contribution("biz_register", (*names, "company_a"), {})], 1
    )
    assert planted.ok is False
