"""Reviewed labels only; every measure, date, identifier and place is invented."""

from pathlib import Path

import pytest
from custodian.tests.test_additions_published_splits import _age
from custodian.tests.test_property_quarter import _parse
from custodian.tests.test_property_sales_export import _export
from custodian.tests.test_property_use_map import _map_path
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.property.bulletin import sales_export_rows
from eii_custodian.publicdata.property.use_map import (
    ANY_USAGE,
    BUILT_MARKER,
    LAND_MARKER,
    NO_USAGE,
    USE_KEYS,
    load_use_map,
    use_lookup,
)

ARABIC_AGE = "80 فأكثر"
REVIEW_DATE = "2026-12-10"
REVIEWER = "model:openai-arabic-property"
# Category text copied from the supplied value-free preflight facts, section 2.
PAIRS = (
    (
        "unmapped_label",
        "فيلا ومجلس",
        "villas or residential houses",
        "residential",
        "built",
    ),
    ("unmapped_label", "مسكن شعبي ومجلس", "(none)", "residential", "built"),
    ("unmapped_usage", "أرض فضاء", "Multiple Commercial Lands", "commercial", "land"),
    (
        "unmapped_label",
        "مبنى خدمات",
        "villas or residential houses",
        "unspecified",
        "built",
    ),
    (
        "unmapped_label",
        "مجلس وملحقاته",
        "villas or residential houses",
        "unspecified",
        "built",
    ),
    (
        "unmapped_label",
        "عمارة سكنية ومحلات",
        "Residential Buildings or Compounds",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "عمارة سكنية ومحلات",
        "villas or residential houses",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "ارض فضاء",
        "villas or residential houses",
        "residential",
        "land",
    ),
    (
        "unmapped_label",
        "ارض فضاء",
        "Residential Buildings or Compounds",
        "residential",
        "land",
    ),
    (
        "unmapped_label",
        "عمارة سكنية ومحلات",
        "Multi-Use Commercial Land",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "مسكن شعبي ومجلس",
        "villas or residential houses",
        "residential",
        "built",
    ),
    ("unmapped_label", "ارض فضاء", "Mix-use Commercial Lands", "mixed", "land"),
    ("unmapped_usage", "أرض فضاء", "Mix-use Commercial Lands", "mixed", "land"),
    ("unmapped_usage", "أرض فضاء", "Mixed-use commercial land", "mixed", "land"),
    (
        "unmapped_label",
        "ست فلل سكنية",
        "villas or residential houses",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "كراج للسيارات",
        "villas or residential houses",
        "unspecified",
        "built",
    ),
    ("unmapped_label", "عمارة سكنية ومحلات", "Commercial", "mixed", "built"),
    (
        "unmapped_label",
        "مبنى وساحة سماوي",
        "villas or residential houses",
        "unspecified",
        "built",
    ),
    (
        "unmapped_label",
        "قصر وملحقاته",
        "villas or residential houses",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "عمارة سكنية ومحلات",
        "Multiple Commercial Lands",
        "mixed",
        "built",
    ),
    ("unmapped_usage", "أرض فضاء", "Commercial Land", "commercial", "land"),
    (
        "unmapped_label",
        "فرن آلي",
        "villas or residential houses",
        "commercial",
        "built",
    ),
    ("unmapped_usage", "أرض فضاء", "Mix- use Commercial Lands", "mixed", "land"),
    ("unmapped_label", "فيلا وملحقان", "(none)", "residential", "built"),
    ("unmapped_label", "فيلا وبيت للسكن", "(none)", "residential", "built"),
    (
        "unmapped_label",
        "عمارة إدارية ومحلات",
        "villas or residential houses",
        "commercial",
        "built",
    ),
    (
        "unmapped_label",
        "دكان وغرفة",
        "villas or residential houses",
        "commercial",
        "built",
    ),
    (
        "unmapped_label",
        "مجمع مكاتب",
        "villas or residential houses",
        "commercial",
        "built",
    ),
    (
        "unmapped_label",
        "فلتان منفصلتان وملحق",
        "villas or residential houses",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "فيلتان من طابقين وملحق",
        "villas or residential houses",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "فلتان منفصلتان وملحق ومجلس",
        "villas or residential houses",
        "residential",
        "built",
    ),
    ("unmapped_usage", "أرض فضاء", "Commercial Office", "commercial", "land"),
    ("unmapped_label", "مبنى اداري سكني", "Commercial Office", "mixed", "built"),
    (
        "unmapped_label",
        "عمارة سكنية و محلات تجارية ودور للسكن",
        "Commercial / Residential",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "فلتان منفصلتان",
        "villas or residential houses",
        "residential",
        "built",
    ),
    ("unmapped_label", "مجمع تجاري سكني", "Commercial", "mixed", "built"),
    ("unmapped_usage", "قسيمة سكنية", "Commercial", "commercial", "land"),
    (
        "unmapped_label",
        "بيوت سكنية ومخازن",
        "Residential Buildings or Compounds",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "بيوت سكنية ومحل تجاري",
        "Residential Buildings or Compounds",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "محلات تجارية وشقق",
        "villas or residential houses",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "بيوت سكنية ومحلات",
        "Multi-Use Commercial Land",
        "mixed",
        "built",
    ),
    ("unmapped_label", "مجمع مكاتب", "Commercial Offices", "commercial", "built"),
    (
        "unmapped_label",
        "مسجد وبيت إمام",
        "villas or residential houses",
        "community",
        "built",
    ),
    ("unmapped_usage", "أرض فضاء", "Buffer zone (uninhabited)", "unspecified", "land"),
    (
        "unmapped_label",
        "ثلاثة فلل وملحق",
        "villas or residential houses",
        "residential",
        "built",
    ),
    (
        "unmapped_label",
        "عمارة تجارية وإداري",
        "villas or residential houses",
        "commercial",
        "built",
    ),
    ("unmapped_label", "مبنى مكاتب", "(none)", "commercial", "built"),
    ("unmapped_label", "مبنى مكاتب", "Commercial Offices", "commercial", "built"),
    ("unmapped_usage", "أرض فضاء", "Government Land", "community", "land"),
    ("unmapped_label", "ارض فضاء", "Mixed-use commercial land", "mixed", "land"),
    (
        "unmapped_label",
        "عمارة سكنية+عمارة تجارية",
        "Multi-Use Commercial Land",
        "mixed",
        "built",
    ),
    ("unmapped_usage", "أرض فضاء", "Land with no specified use", "unspecified", "land"),
    ("unmapped_label", "عمارة إدارية سكنية", "Administrative Use", "mixed", "built"),
    (
        "unmapped_label",
        "عمارة تجارية سكنية",
        "Mixed-use commercial land",
        "mixed",
        "built",
    ),
    ("unmapped_label", "محلات تجارية وشقق سكنية", "Commercial", "mixed", "built"),
    (
        "unmapped_label",
        "شقق فندقية ومحلات تجارية ومكاتب",
        "Residential Buildings or Compounds",
        "mixed",
        "built",
    ),
    (
        "unmapped_label",
        "مكاتب تجارية",
        "Multi-Use Commercial Land",
        "commercial",
        "built",
    ),
)


@pytest.mark.parametrize("age", ["80 +", "80 and Over"], ids=["kept", "english"])
def test_arabic_twin_probe(tmp_path: Path, age: str) -> None:
    parsed = _age(tmp_path, [(age, ARABIC_AGE)])
    assert len(parsed.rows) == 1
    assert parsed.rows[0]["age_group"] == "80 +"


@pytest.mark.parametrize(
    "twin",
    [
        ARABIC_AGE.replace("\u0623", "\u0627"),
        ARABIC_AGE.translate(str.maketrans("80", "\u0668\u0660")),
        ARABIC_AGE.replace(" ", "  "),
        ARABIC_AGE + " ",
    ],
    ids=["bare-alef", "arabic-indic", "double-space", "trailing-space"],
)
def test_near_arabic_twin_refuses(tmp_path: Path, twin: str) -> None:
    with pytest.raises(AdditionError, match=r"^category_unlisted$"):
        _age(tmp_path, [("80 +", twin)])


def test_arabic_duplicate_resolved_key_refuses(tmp_path: Path) -> None:
    with pytest.raises(AdditionError, match=r"^duplicate_key$"):
        _age(tmp_path, [(ARABIC_AGE, ARABIC_AGE), ("80 +", "80 +")])


def test_pair_inventory_is_closed() -> None:
    assert len(PAIRS) == len({(label, usage) for _, label, usage, _, _ in PAIRS}) == 57
    assert sum(reason == "unmapped_label" for reason, *_ in PAIRS) == 47
    assert sum(reason == "unmapped_usage" for reason, *_ in PAIRS) == 10


@pytest.mark.parametrize(
    "reason,label,usage,use_key,marker",
    PAIRS,
    ids=[f"pair-{index:02d}" for index in range(len(PAIRS))],
)
def test_reviewed_pair_census(
    reason: str, label: str, usage: str, use_key: str | None, marker: str
) -> None:
    mappings = load_use_map(_map_path())
    if use_key is None:
        with pytest.raises(AdditionError, match=f"^{reason}$"):
            use_lookup(mappings, "prop_sales", label, usage)
        return
    found = use_lookup(mappings, "prop_sales", label, usage)
    assert (found.use_key, found.marker) == (use_key, marker)
    assert found.usage_value == (usage if marker == LAND_MARKER else ANY_USAGE)
    if marker == LAND_MARKER:
        with pytest.raises(AdditionError, match=r"^unmapped_usage$"):
            use_lookup(mappings, "prop_sales", label, "SYN-UNREVIEWED-USAGE")
    assert (
        sum(
            row.source_id == "prop_sales"
            and row.arabic_label == label
            and row.usage_value in {usage, ANY_USAGE}
            for row in mappings
        )
        == 1
    )


def test_reviewed_pairs_assembly_census(tmp_path: Path) -> None:
    rows = [
        _export(
            nw_l_qr=label,
            usage=None if usage == NO_USAGE else usage,
            encrypted_transaction_number=f"SYN-TX-REVIEW-{index}",
            encrypted_parcel_number=f"SYN-PX-REVIEW-{index}",
        )
        for index, (_, label, usage, key, _) in enumerate(PAIRS)
        if key is not None
    ]
    adapted = sales_export_rows(rows)
    assert not adapted.blocked
    parsed = _parse(
        list(adapted.rows),
        tmp_path,
        use_map=load_use_map(_map_path()),
        source_id="prop_sales",
    )
    assert not parsed.blocked
    assert len(parsed.deals) == len(rows)


def test_effective_keys_and_whole_map_guard() -> None:
    mappings = load_use_map(_map_path())
    dated = {row for row in mappings if row.reviewed_on == REVIEW_DATE}
    assert dated, "no newly reviewed effective keys"
    keys = [(row.source_id, row.arabic_label, row.usage_value) for row in mappings]
    for row in mappings:
        assert row.use_key in USE_KEYS
        if row.source_id == "prop_sales":
            assert row.marker in {LAND_MARKER, BUILT_MARKER}
            if row.marker == LAND_MARKER:
                assert row.usage_value != ANY_USAGE
            else:
                assert row.usage_value == ANY_USAGE
    for row in mappings:
        usages = {
            other.usage_value
            for other in mappings
            if (other.source_id, other.arabic_label)
            == (row.source_id, row.arabic_label)
        }
        assert ANY_USAGE not in usages or usages == {ANY_USAGE}
    effective = {
        use_lookup(mappings, "prop_sales", label, usage)
        for _, label, usage, key, _ in PAIRS
        if key is not None
    }
    assert dated == effective
    assert all(key is not None for _, _, _, key, _ in PAIRS)
    assert len(effective) == 50
    assert sum(row.marker == BUILT_MARKER for row in effective) == 36
    assert sum(row.marker == LAND_MARKER for row in effective) == 14
    assert all(row.reviewer == REVIEWER for row in dated)
    assert keys == sorted(set(keys))


@pytest.mark.parametrize(
    "label",
    [
        "SYN-UNREVIEWED-BUILDING",
        PAIRS[29][1].replace(" ", "\u00a0", 1),
        PAIRS[0][1] + " ",
    ],
    ids=["invented", "no-break-space", "trailing-space"],
)
def test_unreviewed_label_still_refuses(label: str) -> None:
    with pytest.raises(AdditionError, match=r"^unmapped_label$"):
        use_lookup(load_use_map(_map_path()), "prop_sales", label, PAIRS[0][2])


# These spellings are already reviewed on the base; new spellings are checked above.
LAND_LABELS = (PAIRS[2][1], PAIRS[36][1])


@pytest.mark.parametrize("label", LAND_LABELS)
def test_unreviewed_land_usage_still_refuses(label: str) -> None:
    with pytest.raises(AdditionError, match=r"^unmapped_usage$"):
        use_lookup(
            load_use_map(_map_path()), "prop_sales", label, "SYN-UNREVIEWED-USAGE"
        )


@settings(deadline=None)
@given(st.sampled_from(LAND_LABELS), st.text())
def test_generated_unreviewed_land_usage_refuses(label: str, suffix: str) -> None:
    with pytest.raises(AdditionError, match=r"^unmapped_usage$"):
        use_lookup(load_use_map(_map_path()), "prop_sales", label, "SYN-" + suffix)
