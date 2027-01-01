"""The May 2025 activity extract is its own check, never a feed-suite switch."""

from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    FC_NUMBER,
    LEGAL,
    MAIN_NUMBER,
    token,
    write_bundle,
    write_catalogue,
    write_register,
)

from eii_custodian.conformance import check_activity_extract, check_feed
from eii_custodian.conformance.constants import ACTIVITY_TOTAL
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.quality import activity_discrepancies
from eii_custodian.conformance.rules_register import check_register
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
DISTRIBUTION_REASONS = frozenset(
    {
        "QUALITY_SHARE_MISMATCH",
        "MISSING_ISIC_CLASSES",
        "MISSING_MISLEADING_CODES",
    }
)


def _digits(width: int, index: int) -> str:
    return f"{index:0{width}d}"


def _spread(codes: tuple[str, ...], total: int) -> tuple[str, ...]:
    each, extra = divmod(total, len(codes))
    rows: list[str] = []
    for index, code in enumerate(codes):
        rows.extend([code] * (each + (1 if index < extra else 0)))
    return tuple(rows)


# Document 03 section 6.1, the May 2025 activity extract. These are not read from code.
PUBLISHED_TOTAL = 249622
ISIC_COUNT, ISIC_DISTINCT = 211277, 2035
OTHER_COUNT, OTHER_DISTINCT = 11276, 1363
LEGACY_COUNT, LEGACY_DISTINCT = 26844, 1336
LENGTH_COUNT, LENGTH_DISTINCT = 225, 21
MISLEADING_CODE_COUNT = 138
MISLEADING_ACTIVITY_COUNT = 3163


def _matching_codes() -> tuple[tuple[Row, ...], frozenset[str], frozenset[str]]:
    """Build the published bucket sizes from invented codes and the section 6.1 literals."""
    isic_count, isic_distinct = ISIC_COUNT, ISIC_DISTINCT
    other_count, other_distinct = OTHER_COUNT, OTHER_DISTINCT
    legacy_count, legacy_distinct = LEGACY_COUNT, LEGACY_DISTINCT
    length_count, length_distinct = LENGTH_COUNT, LENGTH_DISTINCT
    isic_prefixes = tuple(_digits(4, 1000 + index) for index in range(3))
    other_prefixes = tuple(_digits(4, 9000 + index) for index in range(2))
    isic_codes = tuple(
        isic_prefixes[index // 1000] + _digits(3, index % 1000)
        for index in range(isic_distinct)
    )
    other_codes = tuple(
        other_prefixes[index // 1000] + _digits(3, index % 1000)
        for index in range(other_distinct)
    )
    legacy_codes = tuple(_digits(6, 200000 + index) for index in range(legacy_distinct))
    length_codes = tuple(_digits(5, 30000 + index) for index in range(length_distinct))
    misleading = legacy_codes[:MISLEADING_CODE_COUNT]
    plain = legacy_codes[MISLEADING_CODE_COUNT:]
    codes = (
        _spread(isic_codes, isic_count)
        + _spread(other_codes, other_count)
        + _spread(misleading, MISLEADING_ACTIVITY_COUNT)
        + _spread(plain, legacy_count - MISLEADING_ACTIVITY_COUNT)
        + _spread(length_codes, length_count)
    )
    assert len(codes) == PUBLISHED_TOTAL
    rows = tuple({"activity_code": code} for code in codes)
    return rows, frozenset(isic_prefixes), frozenset(misleading)


def _planted_rows() -> tuple[Row, ...]:
    """The planted one-row extract that does not match the published distribution."""
    return ({"activity_code": "1234567"},)


def _reasons(report_entries: tuple[object, ...]) -> set[str]:
    return {str(getattr(entry, "reason", "")) for entry in report_entries}


def test_register_row_count_does_not_select_the_activity_extract() -> None:
    row = {
        "activity_code": "561000",
        "activity_text": "stand in",
        "is_primary": "true",
        "activity_basis": "register",
    }
    tally = Tally()
    check_register(
        tally,
        {
            "legal_entity": (),
            "establishment": (),
            "establishment_activity": (row,) * ACTIVITY_TOTAL,
        },
        FeedDependencies(),
        NationalityList(),
        None,
    )
    assert DISTRIBUTION_REASONS.isdisjoint(_reasons(tuple(tally.entries())))


def test_matching_activity_extract_passes() -> None:
    rows, classes, misleading = _matching_codes()
    report = check_activity_extract(
        rows,
        isic_classes=classes,
        misleading_legacy_codes=misleading,
    )
    assert report.verdict == "pass"
    assert report.entries == ()


def test_changed_activity_distribution_fails_the_pinned_comparison() -> None:
    rows, classes, misleading = _matching_codes()
    shifted = []
    moved = 0
    for row in rows:
        code = row["activity_code"]
        if moved < 1000 and len(code) == 7 and code[:4] in classes:
            shifted.append({"activity_code": "890" + code[3:]})
            moved += 1
        else:
            shifted.append(row)
    report = check_activity_extract(
        tuple(shifted),
        isic_classes=classes,
        misleading_legacy_codes=misleading,
    )
    defects = activity_discrepancies(
        tuple(row["activity_code"] for row in shifted), classes, misleading
    )
    assert "total" not in defects
    assert any(item.startswith("count:") for item in defects)
    assert _reasons(report.entries) == {"QUALITY_SHARE_MISMATCH"}


def test_a_repeated_code_fails_only_the_distinct_comparison() -> None:
    rows, classes, misleading = _matching_codes()
    codes = [row["activity_code"] for row in rows]
    isic = [code for code in codes if len(code) == 7 and code[:4] in classes]
    victim, donor = isic[0], isic[-1]
    changed = tuple(donor if code == victim else code for code in codes)
    defects = activity_discrepancies(changed, classes, misleading)
    assert "total" not in defects
    assert not any(item.startswith("count:") for item in defects)
    assert any(item.startswith("codes:") for item in defects)
    report = check_activity_extract(
        tuple({"activity_code": code} for code in changed),
        isic_classes=classes,
        misleading_legacy_codes=misleading,
    )
    assert _reasons(report.entries) == {"QUALITY_SHARE_MISMATCH"}


def test_a_mismatched_misleading_set_fails_only_that_comparison() -> None:
    rows, classes, misleading = _matching_codes()
    codes = tuple(row["activity_code"] for row in rows)
    dropped = next(iter(misleading))
    planted = (misleading - {dropped}) | frozenset({"000000"})
    defects = activity_discrepancies(codes, classes, planted)
    assert "total" not in defects
    assert not any(
        item.startswith("count:") or item.startswith("codes:") for item in defects
    )
    assert "misleading_codes" in defects
    report = check_activity_extract(
        rows, isic_classes=classes, misleading_legacy_codes=planted
    )
    assert _reasons(report.entries) == {"QUALITY_SHARE_MISMATCH"}


def test_missing_class_list_is_its_own_reason() -> None:
    report = check_activity_extract(
        _planted_rows(),
        isic_classes=None,
        misleading_legacy_codes=frozenset(),
    )
    assert _reasons(report.entries) == {"MISSING_ISIC_CLASSES"}


def test_missing_misleading_codes_are_their_own_reason() -> None:
    report = check_activity_extract(
        _planted_rows(),
        isic_classes=frozenset({"1234"}),
        misleading_legacy_codes=None,
    )
    assert _reasons(report.entries) == {"MISSING_MISLEADING_CODES"}


def test_one_legacy_activity_is_a_valid_register_feed(tmp_path: Path) -> None:
    main = tmp_path / "main.csv"
    centre = tmp_path / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, (FC_NUMBER,))
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [{"as_of_date": "2026-01-31", "legal_entity_id": LEGAL}],
            "establishment": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "legal_entity_id": LEGAL,
                    "registration_number": MAIN_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                    "registered_cell": CELL,
                    "licence_status": "active",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_code": "561000",
                    "activity_text": "stand in",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
    )
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    report = check_feed(bundle, "business_register.v1", main, centre, cells)
    assert report.verdict == "pass"
    assert DISTRIBUTION_REASONS.isdisjoint(_reasons(report.entries))
