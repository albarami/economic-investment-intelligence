"""Negative cases for the twelve-slug repairs. One input changes; the rest stay valid."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.industry import (
    parse_establishment_size,
    parse_logistics,
)
from eii_custodian.publicdata.additions.municipal import PARSERS as MUNICIPAL
from eii_custodian.publicdata.additions.splits import PARSERS as SPLITS
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.frame.checks import FrameError

REVIEW = Path(__file__).resolve().parents[1] / "publicdata" / "review"
RECEIPT = {"retrieved_utc": "2026-03-04T05:06:07Z", "sha256": "ab" * 32}
_MONTH = "building-permits-issued-by-type-of-permit-and-month-al-daayen-municipality"
_TWO = (
    "number-of-establishments-and-employees-by-size-of-establishment-"
    "and-main-economic-activity-two"
)
_PREVIOUS = (
    "arriving-vessels-gross-and-net-tonnage-by-type-of-vessel-"
    "and-country-of-previous-port"
)
_MALE = "male-population-and-labour-force-by-municipality"


def _entry(source_id: str, slug: str) -> Entry:
    return next(
        entry
        for entry in load_registry()
        if entry.source_id == source_id and entry.slug == slug
    )


def _map() -> dict[str, object]:
    loaded = yaml.safe_load(
        (REVIEW / "additions_municipal.yaml").read_text(encoding="utf-8")
    )
    assert isinstance(loaded, dict)
    return loaded


def test_a_pair_of_two_codes_still_refuses() -> None:
    """English and Arabic of different municipalities are not one code."""
    field_map = json.loads(json.dumps(_map()))
    field_map["geography"][f"permits_muni/{_MONTH}"]["published_names"] = [
        "Doha",
        "الظعاين",
    ]
    with pytest.raises(
        FrameError, match=r"^permits_muni: municipality name disagreement$"
    ):
        MUNICIPAL["permits_muni"](
            _entry("permits_muni", _MONTH),
            [_month()],
            RECEIPT,
            field_map,
            {"frame": REVIEW, "review": REVIEW},
        )


def test_a_pair_that_resolves_to_none_still_refuses() -> None:
    """Two spellings absent from the name list stop the lookup."""
    field_map = json.loads(json.dumps(_map()))
    field_map["geography"][f"permits_muni/{_MONTH}"]["published_names"] = [
        "SYN Nowhere",
        "SYN Nowhere AR",
    ]
    with pytest.raises(FrameError, match=r"unmapped spellings$"):
        MUNICIPAL["permits_muni"](
            _entry("permits_muni", _MONTH),
            [_month()],
            RECEIPT,
            field_map,
            {"frame": REVIEW, "review": REVIEW},
        )


def test_an_empty_declared_size_cell_still_refuses() -> None:
    """A bulletin that names a size field does not treat a blank cell as all."""
    row = {
        "year": "2018",
        "activity_code": "11",
        "main_economic_activity": "SYN Activity",
        "lnsht_lqtsdy_lry_ysy": "SYN-AR",
        "size_of_establishment": "",
        "hjm_lmnsh": "المنشآت 10 مشتغلين فأكثر",
        "indicator": "Employees",
        "lbyn": "SYN-IND",
        "value": 14,
    }
    with pytest.raises(AdditionError) as caught:
        parse_establishment_size(
            _entry("est_size_act", _TWO), [row], RECEIPT, {}, {"review": REVIEW}
        )
    assert caught.value.name == "measure_unparsed"


def test_an_iso_shaped_region_key_is_unreadable() -> None:
    """A three-letter region key is an ISO shape and is not stored."""
    loaded = yaml.safe_load(
        (REVIEW / "additions_industry.yaml").read_text(encoding="utf-8")
    )
    assert isinstance(loaded, dict)
    loaded["region_of_previous_port"]["African Countries"] = "qat"
    with pytest.raises(AdditionError) as caught:
        parse_logistics(
            _entry("trade_logistics", _PREVIOUS),
            [_vessel("African Countries", "Oil Tanker", "Number of Vessels", 3)],
            RECEIPT,
            loaded,
            {"review": REVIEW},
        )
    assert caught.value.name == "field_map_unreadable"


def test_a_region_outside_the_previous_port_crosswalk_stays_counted() -> None:
    """Caribbean is a listed region and not one of the ten previous-port keys."""
    parsed = parse_logistics(
        _entry("trade_logistics", _PREVIOUS),
        [_vessel("Caribbean", "Bulk", "Number of Vessels", 3)],
        RECEIPT,
        {},
        {"review": REVIEW},
    )
    assert parsed.rows == ()
    assert parsed.coverage[0].reason == "region_not_country"
    assert parsed.coverage[0].count == 1


def test_a_male_population_label_in_the_female_slug_refuses(tmp_path: Path) -> None:
    """The other sex's population label is not stored under this slug's sex."""
    frame = tmp_path / "frame"
    frame.mkdir()
    (frame / "municipality_names.csv").write_text(
        "name,municipality_code\nNorth Ward,north_ward\nحي مخترع,north_ward\n",
        encoding="utf-8",
    )
    with pytest.raises(AdditionError) as caught:
        SPLITS["lf_muni_sex"](
            _entry("lf_muni_sex", "female-population-and-labour-force-by-municipality"),
            [_labour("Male Population", 4)],
            RECEIPT,
            {},
            {"frame": frame, "review": REVIEW},
        )
    assert caught.value.name == "category_unlisted"


def test_employed_with_an_extra_letter_is_not_the_omitted_label(tmp_path: Path) -> None:
    """Employed is a whole token. A longer word is not that omission."""
    frame = tmp_path / "frame"
    frame.mkdir()
    (frame / "municipality_names.csv").write_text(
        "name,municipality_code\nNorth Ward,north_ward\nحي مخترع,north_ward\n",
        encoding="utf-8",
    )
    with pytest.raises(AdditionError) as caught:
        SPLITS["lf_muni_sex"](
            _entry("lf_muni_sex", _MALE),
            [_labour("EmployedX", 4)],
            RECEIPT,
            {},
            {"frame": frame, "review": REVIEW},
        )
    assert caught.value.name == "category_unlisted"


@settings(max_examples=12, deadline=None)
@given(suffix=st.characters(min_codepoint=65, max_codepoint=90))
def test_a_region_label_plus_one_letter_is_not_that_region(suffix: str) -> None:
    """A character after the published region is a different label."""
    with pytest.raises(AdditionError) as caught:
        parse_logistics(
            _entry("trade_logistics", _PREVIOUS),
            [_vessel("African Countries" + suffix, "Bulk", "Number of Vessels", 3)],
            RECEIPT,
            {},
            {"review": REVIEW},
        )
    assert caught.value.name == "country_unreviewed"


def _month() -> dict[str, object]:
    return {
        "year": "2018",
        "month": "JANUARY",
        "lshhr": "يناير",
        "type_of_permit": "New Building",
        "nw_lrkhs": "مباني جديدة",
        "number": 6,
    }


def _labour(label: str, count: int) -> dict[str, object]:
    return {
        "year": "2018",
        "municipality": "North Ward",
        "lbldy": "حي مخترع",
        "indicator": label,
        "lmw_shr": "مؤشر",
        "count": count,
    }


def _vessel(label: str, vessel: str, indicator: str, number: int) -> dict[str, object]:
    return {
        "year": "2018",
        "country_of_previous_port": label,
        "bld_lmyn_lsbq": "SYN-AR",
        "vessel_type": vessel,
        "nw_lsfyn": "SYN-AR",
        "indicator": indicator,
        "lbyn": "SYN-AR",
        "number": number,
    }
