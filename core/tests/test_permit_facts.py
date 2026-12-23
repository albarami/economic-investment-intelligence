"""DAT-74 and DAT-147 on the closed construction layer slot."""

import pytest
from test_facts_model import candidate, chain_rows

from eii_core.facts import Fact, fact_id, validate_chain

CODE = "municipality:SYN-aleph"
OFFICIAL = {"kind": "public", "public_code": CODE}
RELEASE = "ab" * 32
AREA = {
    "kind": "area_shape",
    "area_id": f"ma1/{RELEASE[:16]}/polygon/" + "c" * 64,
    "apportioned_from": CODE,
}
LINEAGE = "lin_pub_building_permits_area_c18_v1"


def identity(geography, metric="building_permits"):
    return fact_id(
        release_id=RELEASE,
        metric_key=metric,
        geography=geography,
        period="2025",
        qualifiers={},
    )


def estimate():
    return candidate(
        fact_id=identity(AREA),
        geography=AREA,
        release_id=RELEASE,
        evidence_status="inferred",
        caveat_keys=["apportioned_estimate"],
        lineage_ref=LINEAGE,
    )


def test_official_permit_count():
    row = candidate(
        fact_id=identity(OFFICIAL),
        release_id=RELEASE,
        geography=OFFICIAL,
        lineage_ref="lin_pub_building_permits",
    )
    fact = Fact.model_validate(row)
    assert fact.fact_id == identity(OFFICIAL)
    assert (fact.unit, fact.provenance, fact.evidence_status) == (
        "count",
        "public",
        "observed",
    )


def test_permit_estimate():
    fact = Fact.model_validate(estimate())
    assert fact.fact_id != identity(OFFICIAL)
    assert fact.geography == AREA
    assert fact.evidence_status == "inferred"
    assert fact.caveat_keys == ["apportioned_estimate"]


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"evidence_status": "observed"}, id="observed"),
        {"evidence_status": "still_to_test"},
        {"caveat_keys": []},
        {"caveat_keys": ["calculated"]},
        {"unit": "ratio"},
        {"lineage_ref": "lin_pub_building_permits"},
        {"lineage_ref": "lin_pub_building_permits_area"},
        {"lineage_ref": "lin_pub_population_municipality"},
        {"input_classes": ["public", "user_input"]},
        {"provenance": "synthetic"},
        {"provenance": "simulated"},
        {"provenance": "synthetic", "input_classes": ["synthetic"]},
        {"provenance": "simulated", "input_classes": ["simulated"]},
        {"geography": {**AREA, "extra": "SYN"}},
        {"geography": {**AREA, "kind": "public"}},
        {"geography": {**AREA, "area_id": "SYN-area"}},
        {"geography": {**AREA, "area_id": AREA["area_id"].replace("ab", "de")}},
        {"geography": {"kind": "area_shape", "area_id": AREA["area_id"]}},
    ],
)
def test_invalid_permit_estimate(changes):
    row = estimate()
    with pytest.raises(ValueError, match="geography_invalid"):
        Fact.model_validate({**row, **changes})


@pytest.mark.parametrize(
    "source",
    [
        "",
        "municipality:",
        "municipality: ",
        "zone:SYN-aleph",
        "district:SYN-aleph",
        "release_units",
        CODE + ",municipality:SYN-beth",
        CODE + "|SYN-beth",
    ],
)
def test_invalid_permit_source(source):
    row = estimate()
    row["geography"] = {**AREA, "apportioned_from": source}
    with pytest.raises(ValueError, match="geography_invalid"):
        Fact.model_validate(row)


def test_other_metric_cannot_use_permit_area():
    with pytest.raises(ValueError, match=r"^geography_invalid$"):
        identity(AREA, "population_grid_people")


def test_misspelled_metric():
    with pytest.raises(ValueError, match=r"^metric_unknown$"):
        identity(OFFICIAL, "building_permit")


@pytest.mark.parametrize(
    "transform",
    [
        "",
        "eii_core.calc.apportion.apportion",
        "other.method@C18-v1",
        "eii_core.calc.apportion.apportion@other",
    ],
)
def test_permit_method_and_version(transform):
    lines, sources = chain_rows()
    lines[0].update(
        lineage_id=LINEAGE,
        table_name="pub_building_permits",
        transform="eii_core.calc.apportion.apportion@C18-v1",
    )
    assert validate_chain(LINEAGE, lines, sources) is None
    lines[0]["transform"] = transform
    assert validate_chain(LINEAGE, lines, sources) == "permit_method_invalid"


def test_method_bound_to_the_permit_table():
    lines, sources = chain_rows()
    lines[0].update(
        lineage_id=LINEAGE,
        table_name="pub_building",
        transform="eii_core.calc.apportion.apportion@C18-v1",
    )
    assert validate_chain(LINEAGE, lines, sources) == "permit_method_invalid"


def test_geography_cannot_hold_a_source_list():
    row = estimate()
    row["geography"] = {**AREA, "apportioned_from": [CODE, "municipality:SYN-beth"]}
    with pytest.raises(ValueError, match="string_type"):
        Fact.model_validate(row)
