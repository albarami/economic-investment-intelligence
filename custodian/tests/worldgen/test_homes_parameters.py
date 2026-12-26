"""H1 homes parameters: written manifest values, closed reader, one share home."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import pytest
import yaml
from custodian.tests.worldgen.test_calibration_manifest_gate import EXPECTED
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal

PACKAGE = Path(__file__).resolve().parents[2]
MANIFEST = PACKAGE / "worldgen/calibration_manifest.yaml"
WORLDGEN = PACKAGE / "src/eii_custodian/worldgen"
SOURCE = "worldpop_qat_agesex"
SHARE_PREFIX = "res.labour_accommodation_share"
GROUPS = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "unmapped")

# Document 05 section 3.1 and decisions 0050 and 0219, as standing YAML entries.
WRITTEN = {
    "pop.municipal_total": {
        "status": "ANCHORED",
        "value": "S1",
        "source_keys": ["pop_muni"],
        "source_ids": ["S1"],
        "kind": "Public",
        "rule": (
            "3,219,982 residents in 2025, by municipality; Qatar Open Data "
            "Portal, population and labour force by municipality [S1]"
        ),
    },
    "pop.housing_split": {
        "status": "ANCHORED",
        "value": "S5",
        "source_keys": ["census_hh_type_2020"],
        "source_ids": ["S5"],
        "kind": "Public",
        "rule": (
            "2020 shares by municipality: households 1,516,965; labour camps "
            "1,326,300; public housing and institutions 2,853; portal, "
            "population by type of household, census night 2020 [S5]"
        ),
    },
    "pop.housing_split_drift": {
        "status": "ASSUMED",
        "value": "0",
        "range": ["-5", "5"],
        "sweep": ["-5", "0", "5"],
        "unit": "points",
        "rule": (
            "no post-2020 split is published; the labour-camp share was 60.0% in 2015 "
            "and 46.6% in 2020 [S5], so it moves; percentage points added to the share "
            "of labour_accommodation and taken from family_housing (decision 0219 "
            "items 2 to 4)"
        ),
    },
    "pop.labour_zone_weight": {
        "status": "ANCHORED",
        "value": "S6",
        "source_keys": ["census_zone_lab"],
        "source_ids": ["S6"],
        "kind": "Public",
        "rule": (
            "small (2 to 6 persons) and large (7 or more) labour gatherings "
            "per zone, 2020; statistics authority census layer [S6]"
        ),
    },
    "pop.persons_per_small_gathering": {
        "status": "ASSUMED",
        "value": "4",
        "range": ["2", "6"],
        "sweep": ["2", "4", "6"],
        "rule": "converts small-gathering counts into a zone weight; not published",
    },
    "pop.persons_per_large_gathering": {
        "status": "ASSUMED",
        "value": "25",
        "range": ["10", "60"],
        "sweep": ["10", "25", "60"],
        "rule": "converts large-gathering counts into a zone weight; not published",
    },
    "pop.occupation_by_zone": {
        "status": "ANCHORED",
        "value": "S6",
        "source_keys": ["census_zone_occ"],
        "source_ids": ["S6"],
        "kind": "Public",
        "rule": "employed residents by occupation group per zone, 2020; census layer [S6]",
    },
    "pop.residence_not_measured": {
        "status": "ASSUMED",
        "value": "0.01",
        "range": ["0.01", "0.08"],
        "sweep": ["0.01", "0.03", "0.08"],
        "rule": (
            "residents whose housing class or address is unknown; the default "
            "is the lowest value of the sweep (decision 0050 item 1); a feed built at "
            "3% or 8% is at or above the unknown threshold of DAT-54, is refused by the "
            "residence suite and its sweep run is recorded as refused"
        ),
    },
    "res.employers_per_accommodation": {
        "status": "ASSUMED",
        "value": "3",
        "range": ["1", "3"],
        "sweep": ["1", "2", "3"],
        "rule": "employer groups per accommodation site at most; stresses the dominance rule",
    },
    "res.accommodation_site_size": {
        "status": "ASSUMED",
        "value": "500",
        "range": ["50", "5000"],
        "sweep": ["50", "500", "5000"],
        "rule": "residents per accommodation site, the target mean; not published per site",
    },
    "res.labour_accommodation_share.1": {
        "status": "ASSUMED",
        "value": "0.15",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.15", "0.90"],
    },
    "res.labour_accommodation_share.2": {
        "status": "ASSUMED",
        "value": "0.15",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.15", "0.90"],
    },
    "res.labour_accommodation_share.3": {
        "status": "ASSUMED",
        "value": "0.25",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.25", "0.90"],
    },
    "res.labour_accommodation_share.4": {
        "status": "ASSUMED",
        "value": "0.15",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.15", "0.90"],
    },
    "res.labour_accommodation_share.5": {
        "status": "ASSUMED",
        "value": "0.30",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.30", "0.90"],
    },
    "res.labour_accommodation_share.6": {
        "status": "ASSUMED",
        "value": "0.40",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.40", "0.90"],
    },
    "res.labour_accommodation_share.7": {
        "status": "ASSUMED",
        "value": "0.65",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.65", "0.90"],
    },
    "res.labour_accommodation_share.8": {
        "status": "ASSUMED",
        "value": "0.65",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.65", "0.90"],
    },
    "res.labour_accommodation_share.9": {
        "status": "ASSUMED",
        "value": "0.75",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.75", "0.90"],
    },
    "res.labour_accommodation_share.unmapped": {
        "status": "ASSUMED",
        "value": "0.40",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.40", "0.90"],
    },
    "res.wage_sorting": {
        "status": "ASSUMED",
        "value": "0.3",
        "range": ["0", "0.6"],
        "sweep": ["0", "0.3", "0.6"],
        "rule": (
            "rank correlation between family-housing wage and district median "
            "sale price; sale prices from the portal sales bulletin [S13]"
        ),
    },
    "res.address_staleness": {
        "status": "ASSUMED",
        "value": "0.08",
        "range": ["0.03", "0.15"],
        "sweep": ["0.03", "0.08", "0.15"],
        "rule": "the national share of qualifying movers recorded at a previous cell; not published",
    },
}

WRITTEN["pop.within_zone_weight_source"] = {
    "status": "ASSUMED",
    "value": "agesex_collapsed",
    "range": ["constrained_2020", "agesex_collapsed"],
    "sweep": ["constrained_2020", "agesex_collapsed"],
    "rule": (
        "which of the two anchored surfaces places family-housing residents inside a "
        "zone; the two grids differ in year and in method; the run over "
        "constrained_2020 counts as not made until its reader exists (decision 0243 "
        "item 5)"
    ),
}

SHARE_RULE = (
    "share of that occupation group's workers (persons of the employment feed "
    "only, decision 0050 item 2) whose residence row carries labour_accommodation"
)
for _group in GROUPS:
    WRITTEN[f"{SHARE_PREFIX}.{_group}"]["rule"] = SHARE_RULE

NEEDED = tuple(WRITTEN)
SHARE_TEXTS = (
    "0.15",
    "0.25",
    "0.30",
    "0.40",
    "0.65",
    "0.75",
    "0.90",
    "15%",
    "25%",
    "65%",
    "75%",
)


def _load(path: Path) -> dict:
    loaded = yaml.safe_load(path.read_bytes())
    assert isinstance(loaded, dict)
    return loaded


def _write(path: Path, document: dict) -> Path:
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    return path


def _copy_manifest(tmp_path: Path) -> Path:
    path = tmp_path / "calibration.yaml"
    path.write_bytes(MANIFEST.read_bytes())
    return path


def _share_hits(folder: Path) -> list[str]:
    hits = []
    for path in sorted(folder.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if SHARE_PREFIX in text:
            hits.append(path.relative_to(folder).as_posix())
    return hits


def _share_literals(folder: Path) -> list[str]:
    hits = []
    for path in sorted(folder.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        relative = path.relative_to(folder).as_posix()
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and str(node.value) in SHARE_TEXTS:
                hits.append(f"{relative}:{node.lineno}")
        if any(token in text for token in SHARE_TEXTS) and not any(
            item.startswith(relative) for item in hits
        ):
            hits.append(relative)
    return hits


def test_real_manifest_holds_the_written_values():
    from eii_custodian.worldgen.residence.parameters import read_parameters

    document = _load(MANIFEST)
    for key, expected in WRITTEN.items():
        assert key in document, key
        entry = document[key]
        for field in sorted(entry.keys() | expected.keys()):
            assert field in entry, f"{key}.{field}: missing from manifest"
            assert field in expected, f"{key}.{field}: missing from WRITTEN"
            assert entry[field] == expected[field], f"{key}.{field}"
    parameters = read_parameters(MANIFEST)
    assert parameters.municipal_total == WRITTEN["pop.municipal_total"]["value"]
    assert parameters.housing_split == WRITTEN["pop.housing_split"]["value"]
    assert parameters.housing_split_drift == WRITTEN["pop.housing_split_drift"]["value"]
    assert parameters.labour_zone_weight == WRITTEN["pop.labour_zone_weight"]["value"]
    small = WRITTEN["pop.persons_per_small_gathering"]["value"]
    large = WRITTEN["pop.persons_per_large_gathering"]["value"]
    assert parameters.persons_per_small_gathering == small
    assert parameters.persons_per_large_gathering == large
    assert parameters.occupation_by_zone == WRITTEN["pop.occupation_by_zone"]["value"]
    unknown = WRITTEN["pop.residence_not_measured"]["value"]
    assert parameters.residence_not_measured == unknown
    employers = WRITTEN["res.employers_per_accommodation"]["value"]
    site = WRITTEN["res.accommodation_site_size"]["value"]
    assert parameters.employers_per_accommodation == employers
    assert parameters.accommodation_site_size == site
    for group in GROUPS:
        expected = WRITTEN[f"{SHARE_PREFIX}.{group}"]["value"]
        assert parameters.labour_accommodation_share[group] == expected
    assert parameters.wage_sorting == WRITTEN["res.wage_sorting"]["value"]
    assert parameters.wage_sorting_range == ("0", "0.6")
    assert parameters.address_staleness == WRITTEN["res.address_staleness"]["value"]
    assert "pop.within_zone_weight_source" in document


def test_housing_split_housing_split_drift_and_municipal_total():
    document = _load(MANIFEST)
    for key, source in (("pop.housing_split", "S5"), ("pop.municipal_total", "S1")):
        entry = document[key]
        assert (
            entry.get("status"),
            entry.get("value"),
            entry.get("source_ids"),
            entry.get("kind"),
        ) == ("ANCHORED", source, [source], "Public"), key
    drift = document["pop.housing_split_drift"]
    assert (
        drift.get("status"),
        drift.get("value"),
        drift.get("range"),
        drift.get("sweep"),
        drift.get("unit"),
    ) == ("ASSUMED", "0", ["-5", "5"], ["-5", "0", "5"], "points")
    # The gate's closed entry list admits no calibration-fit value (decision 0062).
    assert set(document) == set(EXPECTED)


@pytest.mark.parametrize("missing", NEEDED)
def test_absent_entry_stops(tmp_path, missing):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    document = _load(_copy_manifest(tmp_path))
    document.pop(missing, None)
    path = _write(tmp_path / "absent.yaml", document)
    with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
        read_parameters(path)


@pytest.mark.parametrize(
    "foreign",
    [
        f"{SHARE_PREFIX}.0",
        f"{SHARE_PREFIX}.10",
        f"{SHARE_PREFIX}.foreign",
        "res.labour_accommodation_share",
    ],
)
def test_group_zero_or_foreign_share_refused(tmp_path, foreign):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    document = _load(_copy_manifest(tmp_path))
    document[foreign] = {
        "status": "ASSUMED",
        "value": "0.15",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.15", "0.90"],
        "rule": "SYN-invented-foreign-share",
    }
    path = _write(tmp_path / "foreign.yaml", document)
    with pytest.raises(WorldRefusal, match=r"^unknown_calibration$"):
        read_parameters(path)


def test_only_one_file_names_the_shares():
    hits = _share_hits(WORLDGEN)
    assert hits == ["residence/parameters.py"]
    residence = WORLDGEN / "residence"
    constants = WORLDGEN / "employment/constants.py"
    assert _share_literals(residence) == []
    text = constants.read_text(encoding="utf-8")
    assert SHARE_PREFIX not in text
    for token in SHARE_TEXTS:
        assert token not in text


def test_population_reader_admits_the_new_keys():
    from eii_custodian.worldgen.population_weights import KEY, read_parameters

    document = _load(MANIFEST)
    body = json.dumps(
        {KEY: document[KEY]}, sort_keys=True, separators=(",", ":")
    ).encode()
    result = read_parameters(MANIFEST)
    assert result.source_id == SOURCE
    assert result.manifest_sha256 == hashlib.sha256(body).hexdigest()
    assert "pop.within_zone_weight_source" in document


def _ready(tmp_path: Path) -> tuple[Path, dict]:
    path = _copy_manifest(tmp_path)
    return path, _load(path)


@pytest.mark.parametrize("value", ["agesex_collapsed", "constrained_2020"])
def test_within_zone_weight_source(tmp_path, value):
    from eii_custodian.worldgen import population_weights
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path, document = _ready(tmp_path)
    document["pop.within_zone_weight_source"] = {
        **WRITTEN["pop.within_zone_weight_source"],
        "value": value,
    }
    _write(path, document)
    result = read_parameters(path)
    assert result.within_zone_weight_source == value
    assert population_weights.read_parameters(
        path
    ) == population_weights.read_parameters(MANIFEST)
    document["pop.within_zone_weight_source"]["value"] = (
        "constrained_2020" if value == "agesex_collapsed" else "agesex_collapsed"
    )
    _write(path, document)
    assert read_parameters(path).sha256 != result.sha256


@pytest.mark.parametrize(
    "value", ["foreign", "agesex_collapsed_extra", "preagesex_collapsed"]
)
def test_weight_source_foreign_word(tmp_path, value):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path, document = _ready(tmp_path)
    document["pop.within_zone_weight_source"] = {
        **WRITTEN["pop.within_zone_weight_source"],
        "value": value,
        "sweep": ["constrained_2020", "agesex_collapsed", value],
    }
    _write(path, document)
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_parameters(path)


def _extra_field(doc):
    doc["res.labour_accommodation_share.1"] = {
        **doc["res.labour_accommodation_share.1"],
        "extra": "SYN",
    }


def _drop_value(doc):
    doc["pop.residence_not_measured"].pop("value")


def _empty_source(doc):
    doc["pop.municipal_total"]["source_ids"] = []


def _assumed_as_anchored(doc):
    doc["pop.residence_not_measured"]["status"] = "ANCHORED"


def _drop_range(doc):
    doc["res.wage_sorting"].pop("range")


def _range_as_text(doc):
    doc["res.wage_sorting"]["range"] = "0 to 0.6"


def _value_outside_sweep(doc):
    doc["res.wage_sorting"]["value"] = "0.9"


def _value_not_text(doc):
    doc["res.wage_sorting"]["value"] = 1


def _unknown_pop(doc):
    doc["pop.employed_total"] = {"status": "ANCHORED"}


def _entry_not_mapping(doc):
    doc["res.wage_sorting"] = "SYN"


def _anchored_wrong_status(doc):
    doc["pop.municipal_total"]["status"] = "ASSUMED"


def _empty_value(doc):
    doc["res.wage_sorting"]["value"] = ""


def _empty_range(doc):
    doc["res.wage_sorting"]["range"] = []


def _range_of_numbers(doc):
    doc["res.wage_sorting"]["range"] = [0, "0.3"]
    doc["res.wage_sorting"]["sweep"] = [0, "0.3"]


def _sorting(low_to_high, value):
    """The sorting entry with these ends, all of them in its sweep."""

    def change(doc):
        sweep = sorted({*low_to_high, value})
        doc["res.wage_sorting"].update(range=low_to_high, sweep=sweep, value=value)

    return change


def _empty_sweep(doc):
    doc["res.wage_sorting"]["sweep"] = []


@pytest.mark.parametrize(
    "mutate,code",
    [
        pytest.param(_extra_field, "invalid_calibration", id="extra_field"),
        pytest.param(_drop_value, "missing_calibration", id="drop_value"),
        pytest.param(_empty_source, "missing_calibration", id="empty_source"),
        pytest.param(_assumed_as_anchored, "invalid_calibration", id="wrong_status"),
        pytest.param(_drop_range, "missing_calibration", id="drop_range"),
        pytest.param(_range_as_text, "invalid_calibration", id="range_as_text"),
        pytest.param(_range_of_numbers, "invalid_calibration", id="range_of_numbers"),
        pytest.param(
            _sorting(["0.3"], "0.3"), "invalid_calibration", id="range_of_one"
        ),
        pytest.param(
            _sorting(["0", "SYN", "0.6"], "0.3"),
            "invalid_calibration",
            id="range_of_three",
        ),
        pytest.param(
            _sorting(["0", "mild"], "0"), "invalid_calibration", id="range_in_words"
        ),
        pytest.param(
            _sorting(["0.6", "0"], "0.3"), "invalid_calibration", id="range_turned"
        ),
        pytest.param(
            _sorting(["0", "1.05"], "0.3"), "invalid_calibration", id="range_above"
        ),
        pytest.param(
            _sorting(["-1.05", "0.6"], "0.3"), "invalid_calibration", id="range_below"
        ),
        pytest.param(
            _sorting(["0", "0.6"], "0.61"), "invalid_calibration", id="value_outside"
        ),
        pytest.param(_value_outside_sweep, "invalid_calibration", id="outside_sweep"),
        pytest.param(_value_not_text, "invalid_calibration", id="value_not_text"),
        pytest.param(_unknown_pop, "unknown_calibration", id="unknown_pop"),
        pytest.param(_entry_not_mapping, "invalid_calibration", id="entry_not_mapping"),
        pytest.param(
            _anchored_wrong_status, "missing_calibration", id="anchored_wrong_status"
        ),
        pytest.param(_empty_value, "invalid_calibration", id="empty_value"),
        pytest.param(_empty_range, "invalid_calibration", id="empty_range"),
        pytest.param(_empty_sweep, "invalid_calibration", id="empty_sweep"),
    ],
)
def test_homes_reader_refusal_branches(tmp_path, mutate, code):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path, document = _ready(tmp_path)
    mutate(document)
    _write(path, document)
    with pytest.raises(WorldRefusal, match=r"^" + code + "$"):
        read_parameters(path)


def test_another_range_of_the_sorting_is_handed_on(tmp_path):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path, document = _ready(tmp_path)
    _sorting(["-0.2", "0.8"], "0.5")(document)
    _write(path, document)
    parameters = read_parameters(path)
    assert parameters.wage_sorting_range == ("-0.2", "0.8")
    assert parameters.wage_sorting == "0.5"


def test_field_that_an_entry_holds_twice_refused(tmp_path):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path = _copy_manifest(tmp_path)
    source = path.read_text(encoding="utf-8")
    line = '  range: ["0", "0.6"]\n'
    assert source.count(line) == 1
    path.write_text(
        source.replace(line, '  range: ["0.3", "0.6"]\n' + line), encoding="utf-8"
    )
    with pytest.raises(WorldRefusal, match=r"^duplicate_calibration$"):
        read_parameters(path)


def test_duplicate_homes_key_refused(tmp_path):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path = _copy_manifest(tmp_path)
    path.write_bytes(
        path.read_bytes()
        + b'\nres.wage_sorting:\n  status: ASSUMED\n  value: "0.3"\n'
        + b'  range: ["0", "0.6"]\n  sweep: ["0", "0.3", "0.6"]\n'
    )
    with pytest.raises(WorldRefusal, match=r"^duplicate_calibration$"):
        read_parameters(path)


def test_unreadable_manifest_refused(tmp_path):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    with pytest.raises(WorldRefusal, match=r"^missing_calibration$"):
        read_parameters(tmp_path / "absent.yaml")


def test_non_mapping_manifest_refused(tmp_path):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    path = tmp_path / "list.yaml"
    path.write_text("- SYN\n")
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        read_parameters(path)


@settings(deadline=None)
@given(
    suffix=st.from_regex(r"[a-z][a-z0-9_]{0,11}", fullmatch=True).filter(
        lambda text: text not in GROUPS
    )
)
def test_generated_foreign_share_refused(tmp_path_factory, suffix):
    from eii_custodian.worldgen.residence.parameters import read_parameters

    tmp_path = tmp_path_factory.mktemp("foreign")
    document = _load(_copy_manifest(tmp_path))
    document[f"{SHARE_PREFIX}.{suffix}"] = {
        "status": "ASSUMED",
        "value": "0.15",
        "range": ["0", "0.90"],
        "sweep": ["0", "0.15", "0.90"],
        "rule": "SYN-invented-foreign-share",
    }
    path = _write(tmp_path / "foreign.yaml", document)
    with pytest.raises(WorldRefusal, match=r"^unknown_calibration$"):
        read_parameters(path)
